from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Mapping, Sequence, TypedDict

OSRM_ROUTE_URL = "https://router.project-osrm.org/route/v1/driving/"
OSRM_QUERY = "?overview=false&steps=true&geometries=geojson"
USER_AGENT = "food-rescue-dispatch-visualizer/1.0"
TRIPS_PER_REQUEST = 30
LEGS_PER_TRIP = 3
MIN_SECONDS_BETWEEN_REQUESTS = 1.0
REQUEST_TIMEOUT_SECONDS = 30
COORDINATE_DECIMALS = 5

RoutePoints = list[list[float]]
RawTrip = Mapping[str, float]


class OsrmGeometry(TypedDict):
    coordinates: list[list[float]]


class OsrmStep(TypedDict):
    geometry: OsrmGeometry


class OsrmLeg(TypedDict):
    steps: list[OsrmStep]


class RoutingUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class Coordinate:
    lat: float
    lon: float

    def to_osrm(self) -> str:
        return f"{self.lon:.{COORDINATE_DECIMALS}f},{self.lat:.{COORDINATE_DECIMALS}f}"


@dataclass(frozen=True)
class Trip:
    order_id: int
    start: Coordinate
    pickup: Coordinate
    dropoff: Coordinate

    @property
    def to_pickup_key(self) -> str:
        return build_leg_key(self.start, self.pickup)

    @property
    def to_dropoff_key(self) -> str:
        return build_leg_key(self.pickup, self.dropoff)


def build_leg_key(origin: Coordinate, destination: Coordinate) -> str:
    return f"{origin.to_osrm()};{destination.to_osrm()}"


class RoadRouter:
    def __init__(self, cache_path: Path) -> None:
        self._cache_path = cache_path
        self._leg_cache: dict[str, RoutePoints] = self._read_cache()
        self._lock = threading.Lock()
        self._last_request_at = 0.0

    def get_trip_routes(self, trips: Sequence[Trip]) -> dict[int, dict[str, RoutePoints]]:
        with self._lock:
            uncached_trips = [trip for trip in trips if not self._is_cached(trip)]
            try:
                for batch in split_into_batches(uncached_trips, TRIPS_PER_REQUEST):
                    self._leg_cache.update(self._fetch_legs(batch))
            finally:
                if uncached_trips:
                    self._write_cache()
            return {
                trip.order_id: {
                    "to_pickup": self._leg_cache[trip.to_pickup_key],
                    "to_dropoff": self._leg_cache[trip.to_dropoff_key],
                }
                for trip in trips
            }

    def _is_cached(self, trip: Trip) -> bool:
        return trip.to_pickup_key in self._leg_cache and trip.to_dropoff_key in self._leg_cache

    def _fetch_legs(self, trips: Sequence[Trip]) -> dict[str, RoutePoints]:
        waypoints = [point for trip in trips for point in (trip.start, trip.pickup, trip.dropoff)]
        legs = self._request_route_legs(waypoints)
        return {
            key: extract_leg_points(legs[index * LEGS_PER_TRIP + offset])
            for index, trip in enumerate(trips)
            for offset, key in enumerate((trip.to_pickup_key, trip.to_dropoff_key))
        }

    def _request_route_legs(self, waypoints: Sequence[Coordinate]) -> list[OsrmLeg]:
        self._wait_for_rate_limit()
        url = OSRM_ROUTE_URL + ";".join(point.to_osrm() for point in waypoints) + OSRM_QUERY
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                body = json.load(response)
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            raise RoutingUnavailableError(f"Routing service request failed: {error}") from error
        finally:
            self._last_request_at = time.monotonic()
        if body.get("code") != "Ok":
            raise RoutingUnavailableError(f"Routing service returned {body.get('code')}")
        return body["routes"][0]["legs"]

    def _wait_for_rate_limit(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < MIN_SECONDS_BETWEEN_REQUESTS:
            time.sleep(MIN_SECONDS_BETWEEN_REQUESTS - elapsed)

    def _read_cache(self) -> dict[str, RoutePoints]:
        if not self._cache_path.exists():
            return {}
        return json.loads(self._cache_path.read_text(encoding="utf-8"))

    def _write_cache(self) -> None:
        self._cache_path.parent.mkdir(parents=True, exist_ok=True)
        self._cache_path.write_text(json.dumps(self._leg_cache), encoding="utf-8")


def extract_leg_points(leg: OsrmLeg) -> RoutePoints:
    points = [
        [round(lat, COORDINATE_DECIMALS), round(lon, COORDINATE_DECIMALS)]
        for step in leg["steps"]
        for lon, lat in step["geometry"]["coordinates"]
    ]
    return [point for index, point in enumerate(points) if index == 0 or point != points[index - 1]]


def split_into_batches(trips: Sequence[Trip], batch_size: int) -> Iterator[Sequence[Trip]]:
    for start in range(0, len(trips), batch_size):
        yield trips[start:start + batch_size]


def parse_trips(raw_trips: Sequence[RawTrip]) -> list[Trip]:
    try:
        return [
            Trip(
                order_id=int(raw["order_id"]),
                start=Coordinate(float(raw["s_lat"]), float(raw["s_lon"])),
                pickup=Coordinate(float(raw["p_lat"]), float(raw["p_lon"])),
                dropoff=Coordinate(float(raw["d_lat"]), float(raw["d_lon"])),
            )
            for raw in raw_trips
        ]
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Invalid trip data: {error}") from error
