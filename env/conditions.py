from __future__ import annotations

import math
from dataclasses import dataclass, fields, replace
from enum import Enum
from typing import Mapping, Sequence

import numpy as np

from env.data_loader import Driver, Order, haversine_km

Location = tuple[float, float]

DAY_STREAM = 7001
INCIDENT_STREAM = 7002
DAY_START_MIN = 480
WEATHER_BLOCK_MIN = 150
WEATHER_BLOCK_COUNT = 4

RUSH_WINDOWS: tuple[tuple[int, int], ...] = ((645, 735), (840, 930))
TRAFFIC_SLOWDOWN = 0.5
HEAT_SLACK_FACTOR = 0.75

ZONE_COUNT = 3
ZONE_RADIUS_KM = (1.0, 2.0)
ZONE_DURATION_MIN = (180, 360)
ZONE_DELAY_MIN = 8
ZONE_RISK_FACTOR = 1.5

MIN_EXPERIENCE_YEARS = 2
MAX_EXPERIENCE_YEARS = 10
NOVICE_FACTOR = 1.3
EXPERT_FACTOR = 0.7

MAX_BREAKDOWN_RISK = 0.5
BREAKDOWN_REPAIR_MIN = 60
POLICE_STOP_CHANCE = 0.05
PICKUP_DELAY_CHANCE = 0.15
INCIDENT_DELAY_MIN = (5, 15)

FULL_TANK_KM = 120.0
MIN_STARTING_FUEL_KM = 20.0
FUEL_RESERVE_KM = 10.0
REFUEL_MIN = 10

DOWNTOWN: Location = (40.4406, -79.9959)
DOWNTOWN_RADIUS_KM = 5.0
PARKING_BASE_MIN = 2.0
PARKING_DOWNTOWN_MIN = 4.0
PARKING_RUSH_MIN = 2.0

SERVICE_MIN = 4
KM_PER_DEGREE = 111.32


class Weather(str, Enum):
    CLEAR = "clear"
    RAIN = "rain"
    SNOW = "snow"
    HOT = "hot"


class VehicleCondition(str, Enum):
    GOOD = "good"
    WORN = "worn"
    POOR = "poor"


class TripOutcome(str, Enum):
    DELIVERED = "delivered"
    LATE = "late"
    BREAKDOWN = "breakdown"


WEATHER_SLOWDOWN: Mapping[Weather, float] = {
    Weather.CLEAR: 0.0,
    Weather.RAIN: 0.15,
    Weather.SNOW: 0.35,
    Weather.HOT: 0.0,
}
WEATHER_RISK_FACTOR: Mapping[Weather, float] = {
    Weather.CLEAR: 1.0,
    Weather.RAIN: 1.5,
    Weather.SNOW: 2.0,
    Weather.HOT: 1.0,
}
VEHICLE_BREAKDOWN_CHANCE: Mapping[VehicleCondition, float] = {
    VehicleCondition.GOOD: 0.01,
    VehicleCondition.WORN: 0.04,
    VehicleCondition.POOR: 0.10,
}
VEHICLE_SHARES: Mapping[VehicleCondition, float] = {
    VehicleCondition.GOOD: 0.5,
    VehicleCondition.WORN: 0.3,
    VehicleCondition.POOR: 0.2,
}
SEASONS: tuple[Mapping[Weather, float], ...] = (
    {Weather.CLEAR: 0.35, Weather.RAIN: 0.15, Weather.SNOW: 0.50},
    {Weather.CLEAR: 0.35, Weather.RAIN: 0.30, Weather.HOT: 0.35},
)


@dataclass(frozen=True)
class ConditionSettings:
    weather: bool = True
    heat: bool = True
    traffic: bool = True
    construction: bool = True
    experience: bool = True
    vehicle: bool = True
    breakdown: bool = True
    police: bool = True
    pickup_delay: bool = True
    fuel: bool = True
    parking: bool = True
    forced_weather: Weather | None = None

    @classmethod
    def names(cls) -> tuple[str, ...]:
        return tuple(field.name for field in fields(cls) if field.name != "forced_weather")

    @classmethod
    def only(cls, *enabled: str) -> ConditionSettings:
        unknown = set(enabled) - set(cls.names())
        if unknown:
            raise ValueError(f"unknown condition: {', '.join(sorted(unknown))}")
        return cls(**{name: name in enabled for name in cls.names()})

    def without(self, name: str) -> ConditionSettings:
        if name not in self.names():
            raise ValueError(f"unknown condition: {name}")
        return replace(self, **{name: False})

    def enabled_names(self) -> tuple[str, ...]:
        return tuple(name for name in self.names() if getattr(self, name))


@dataclass(frozen=True)
class WeatherBlock:
    start: int
    end: int
    weather: Weather


@dataclass(frozen=True)
class ConstructionZone:
    lat: float
    lon: float
    radius_km: float
    start: int
    end: int

    def is_active(self, minute: int) -> bool:
        return self.start <= minute < self.end


@dataclass(frozen=True)
class DriverProfile:
    experience_years: int
    vehicle: VehicleCondition
    starting_fuel_km: float


@dataclass(frozen=True)
class TripDelays:
    weather_min: int = 0
    traffic_min: int = 0
    construction_min: int = 0
    parking_min: int = 0

    def plus(self, other: TripDelays) -> TripDelays:
        return TripDelays(
            weather_min=self.weather_min + other.weather_min,
            traffic_min=self.traffic_min + other.traffic_min,
            construction_min=self.construction_min + other.construction_min,
            parking_min=self.parking_min + other.parking_min,
        )


@dataclass(frozen=True)
class Leg:
    start: Location
    end: Location
    km: float


@dataclass(frozen=True)
class LegPlan:
    drive_min: int
    zone_crossings: int
    delays: TripDelays

    @property
    def stopped_min(self) -> int:
        return self.delays.construction_min + self.delays.parking_min


@dataclass(frozen=True)
class TripPlan:
    pickup_min: int
    delivery_min: int
    breakdown_risk: float
    refuel_min: int
    delays: TripDelays = TripDelays()

    @property
    def total_min(self) -> int:
        return self.pickup_min + self.delivery_min


@dataclass(frozen=True)
class Incidents:
    police_min: int
    pickup_delay_min: int
    breakdown_fraction: float | None


def is_rush_hour(minute: int) -> bool:
    return any(start <= minute <= end for start, end in RUSH_WINDOWS)


def interpolate(start: Location, end: Location, fraction: float) -> Location:
    return (
        start[0] + (end[0] - start[0]) * fraction,
        start[1] + (end[1] - start[1]) * fraction,
    )


def _to_local_km(point: Location, center: Location) -> Location:
    km_per_lon_degree = KM_PER_DEGREE * math.cos(math.radians(center[0]))
    return (point[1] - center[1]) * km_per_lon_degree, (point[0] - center[0]) * KM_PER_DEGREE


def crosses_circle(start: Location, end: Location, zone: ConstructionZone) -> bool:
    start_x, start_y = _to_local_km(start, (zone.lat, zone.lon))
    end_x, end_y = _to_local_km(end, (zone.lat, zone.lon))
    delta_x, delta_y = end_x - start_x, end_y - start_y
    length_squared = delta_x**2 + delta_y**2
    if length_squared == 0.0:
        return math.hypot(start_x, start_y) <= zone.radius_km
    closest = min(1.0, max(0.0, -(start_x * delta_x + start_y * delta_y) / length_squared))
    return math.hypot(start_x + closest * delta_x, start_y + closest * delta_y) <= zone.radius_km


def measure_downtown_share(start: Location, end: Location) -> float:
    start_x, start_y = _to_local_km(start, DOWNTOWN)
    end_x, end_y = _to_local_km(end, DOWNTOWN)
    delta_x, delta_y = end_x - start_x, end_y - start_y
    length_squared = delta_x**2 + delta_y**2
    distance_excess = start_x**2 + start_y**2 - DOWNTOWN_RADIUS_KM**2
    if length_squared == 0.0:
        return 1.0 if distance_excess <= 0.0 else 0.0
    midpoint = -(start_x * delta_x + start_y * delta_y) / length_squared
    half_width_squared = midpoint**2 - distance_excess / length_squared
    if half_width_squared <= 0.0:
        return 0.0
    half_width = math.sqrt(half_width_squared)
    return max(0.0, min(1.0, midpoint + half_width) - max(0.0, midpoint - half_width))


def _draw_weather(rng: np.random.Generator) -> tuple[WeatherBlock, ...]:
    season = SEASONS[int(rng.integers(len(SEASONS)))]
    kinds = list(season)
    picks = rng.choice(len(kinds), size=WEATHER_BLOCK_COUNT, p=list(season.values()))
    return tuple(
        WeatherBlock(
            start=DAY_START_MIN + index * WEATHER_BLOCK_MIN,
            end=DAY_START_MIN + (index + 1) * WEATHER_BLOCK_MIN,
            weather=kinds[int(pick)],
        )
        for index, pick in enumerate(picks)
    )


def _draw_zone(rng: np.random.Generator, orders: Sequence[Order]) -> ConstructionZone:
    order = orders[int(rng.integers(len(orders)))]
    lat, lon = interpolate((order.p_lat, order.p_lon), (order.d_lat, order.d_lon), float(rng.random()))
    start = int(rng.integers(DAY_START_MIN, DAY_START_MIN + 300))
    return ConstructionZone(
        lat=lat,
        lon=lon,
        radius_km=float(rng.uniform(*ZONE_RADIUS_KM)),
        start=start,
        end=start + int(rng.integers(*ZONE_DURATION_MIN)),
    )


def _draw_profile(rng: np.random.Generator) -> DriverProfile:
    vehicles = list(VEHICLE_SHARES)
    return DriverProfile(
        experience_years=int(rng.integers(MIN_EXPERIENCE_YEARS, MAX_EXPERIENCE_YEARS + 1)),
        vehicle=vehicles[int(rng.choice(len(vehicles), p=list(VEHICLE_SHARES.values())))],
        starting_fuel_km=float(rng.uniform(MIN_STARTING_FUEL_KM, FULL_TANK_KM)),
    )


class DayConditions:
    def __init__(
        self,
        settings: ConditionSettings,
        orders: Sequence[Order],
        drivers: Sequence[Driver],
        *,
        seed: int,
        speed_km_per_min: float,
    ) -> None:
        rng = np.random.default_rng([DAY_STREAM, seed])
        self.settings = settings
        self.seed = seed
        self.speed_km_per_min = speed_km_per_min
        self.weather_blocks = tuple(self._visible_block(block) for block in _draw_weather(rng))
        drawn_zones = tuple(_draw_zone(rng, orders) for _ in range(ZONE_COUNT)) if orders else ()
        self.zones = drawn_zones if settings.construction else ()
        self.profiles = {driver.driver_id: _draw_profile(rng) for driver in drivers}

    def _visible_block(self, block: WeatherBlock) -> WeatherBlock:
        weather = self.settings.forced_weather or block.weather
        is_enabled = self.settings.heat if weather is Weather.HOT else self.settings.weather
        return replace(block, weather=weather if is_enabled else Weather.CLEAR)

    def weather_at(self, minute: int) -> Weather:
        for block in self.weather_blocks:
            if minute < block.end:
                return block.weather
        return self.weather_blocks[-1].weather

    def weather_slowdown(self, minute: int) -> float:
        return WEATHER_SLOWDOWN[self.weather_at(minute)]

    def traffic_slowdown(self, minute: int) -> float:
        return TRAFFIC_SLOWDOWN if self.settings.traffic and is_rush_hour(minute) else 0.0

    def experience_factor(self, driver_id: int) -> float:
        if not self.settings.experience:
            return 1.0
        years = self.profiles[driver_id].experience_years
        share = (years - MIN_EXPERIENCE_YEARS) / (MAX_EXPERIENCE_YEARS - MIN_EXPERIENCE_YEARS)
        return NOVICE_FACTOR + (EXPERT_FACTOR - NOVICE_FACTOR) * share

    def apply_heat(self, order: Order) -> Order:
        if not order.perishable or self.weather_at(order.arrival_time) is not Weather.HOT:
            return order
        slack = order.deadline - order.arrival_time - order.trip_minutes
        return replace(
            order, deadline=order.arrival_time + order.trip_minutes + int(slack * HEAT_SLACK_FACTOR)
        )

    def ideal_trip_minutes(self, trip_km: float) -> int:
        return max(1, math.ceil(trip_km / self.speed_km_per_min) + SERVICE_MIN)

    def move_pickup(self, order: Order, location: Location) -> Order:
        trip_km = haversine_km(*location, order.d_lat, order.d_lon)
        return replace(
            order,
            p_lat=location[0],
            p_lon=location[1],
            trip_km=trip_km,
            trip_minutes=self.ideal_trip_minutes(trip_km),
        )

    def _parking_min(self, location: Location, minute: int) -> int:
        if not self.settings.parking:
            return 0
        closeness = max(0.0, 1.0 - haversine_km(*location, *DOWNTOWN) / DOWNTOWN_RADIUS_KM)
        rush_min = PARKING_RUSH_MIN if closeness > 0.0 and is_rush_hour(minute) else 0.0
        return round(PARKING_BASE_MIN + PARKING_DOWNTOWN_MIN * closeness + rush_min)

    def _active_crossings(self, start: Location, end: Location, minute: int) -> int:
        return sum(zone.is_active(minute) and crosses_circle(start, end, zone) for zone in self.zones)

    def _breakdown_risk(self, driver_id: int, minute: int, zone_crossings: int) -> float:
        if not self.settings.breakdown:
            return 0.0
        vehicle = self.profiles[driver_id].vehicle if self.settings.vehicle else VehicleCondition.GOOD
        zone_factor = ZONE_RISK_FACTOR if zone_crossings else 1.0
        risk = (
            VEHICLE_BREAKDOWN_CHANCE[vehicle]
            * WEATHER_RISK_FACTOR[self.weather_at(minute)]
            * zone_factor
            * self.experience_factor(driver_id)
        )
        return min(MAX_BREAKDOWN_RISK, risk)

    def needs_refuel(self, fuel_km: float, trip_km: float) -> bool:
        return self.settings.fuel and fuel_km < trip_km + FUEL_RESERVE_KM

    def plan_trip(
        self, driver_id: int, order: Order, *, start: Location, fuel_km: float, minute: int
    ) -> TripPlan:
        pickup: Location = (order.p_lat, order.p_lon)
        dropoff: Location = (order.d_lat, order.d_lon)
        pickup_leg = Leg(start, pickup, haversine_km(*start, *pickup))
        to_pickup = self._plan_leg(driver_id, pickup_leg, minute)
        to_dropoff = self._plan_leg(driver_id, Leg(pickup, dropoff, order.trip_km), minute)
        refuel_min = REFUEL_MIN if self.needs_refuel(fuel_km, pickup_leg.km + order.trip_km) else 0
        return TripPlan(
            pickup_min=max(1, to_pickup.drive_min) + to_pickup.stopped_min + refuel_min,
            delivery_min=to_dropoff.drive_min + to_dropoff.stopped_min + SERVICE_MIN,
            breakdown_risk=self._breakdown_risk(
                driver_id, minute, to_pickup.zone_crossings + to_dropoff.zone_crossings
            ),
            refuel_min=refuel_min,
            delays=to_pickup.delays.plus(to_dropoff.delays),
        )

    def _plan_leg(self, driver_id: int, leg: Leg, minute: int) -> LegPlan:
        weather_slowdown = self.weather_slowdown(minute) * self.experience_factor(driver_id)
        traffic_slowdown = self.traffic_slowdown(minute) * measure_downtown_share(leg.start, leg.end)
        clear_min = leg.km / self.speed_km_per_min
        weather_drive_min = math.ceil(clear_min * (1.0 + weather_slowdown))
        drive_min = math.ceil(clear_min * (1.0 + weather_slowdown + traffic_slowdown))
        zone_crossings = self._active_crossings(leg.start, leg.end, minute)
        return LegPlan(
            drive_min=drive_min,
            zone_crossings=zone_crossings,
            delays=TripDelays(
                weather_min=weather_drive_min - math.ceil(clear_min),
                traffic_min=drive_min - weather_drive_min,
                construction_min=zone_crossings * ZONE_DELAY_MIN,
                parking_min=self._parking_min(leg.end, minute),
            ),
        )

    def draw_incidents(
        self, driver_id: int, order_id: int, *, attempt: int, breakdown_risk: float
    ) -> Incidents:
        rng = np.random.default_rng([INCIDENT_STREAM, self.seed, driver_id, order_id, attempt])
        police_roll, pickup_roll, breakdown_roll, breakdown_fraction = rng.random(4)
        shortest, longest = INCIDENT_DELAY_MIN
        police_min, pickup_delay_min = rng.integers(shortest, longest + 1, size=2)
        police_chance = POLICE_STOP_CHANCE * self.experience_factor(driver_id)
        is_stopped = self.settings.police and police_roll < police_chance
        is_pickup_late = self.settings.pickup_delay and pickup_roll < PICKUP_DELAY_CHANCE
        return Incidents(
            police_min=int(police_min) if is_stopped else 0,
            pickup_delay_min=int(pickup_delay_min) if is_pickup_late else 0,
            breakdown_fraction=float(breakdown_fraction) if breakdown_roll < breakdown_risk else None,
        )
