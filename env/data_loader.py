"""FoodGo Zenodo dataset loader and synthetic dynamic scenario generator.

Author: Sultan Sakyp
Module: Environment & Data Pipeline
"""

from __future__ import annotations

import csv
import json
import math
import os
import sys
from dataclasses import dataclass
from typing import List, Tuple

import numpy as np


def resource_path(relative_path: str) -> str:
    """Resolve path for both source runs and PyInstaller --onefile bundles."""
    base_path = getattr(sys, "_MEIPASS", os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    return os.path.join(base_path, relative_path)


def hhmm_to_minutes(hhmm: int | str) -> int:
    """Convert HHMM integer/string (e.g. 930 -> 570, 1700 -> 1020) to minutes."""
    val = int(hhmm)
    hours = val // 100
    minutes = val % 100
    return hours * 60 + minutes


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two lat/lon points."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


@dataclass
class Order:
    """Represents a single food rescue donation order."""
    order_id: int
    quantity: int
    perishable: bool
    p_lat: float
    p_lon: float
    d_lat: float
    d_lon: float
    arrival_time: int       # synthetic arrival time in minutes
    deadline: int           # spoilage / delivery deadline in minutes
    trip_km: float          # pickup -> dropoff distance in km
    trip_minutes: int       # pickup -> dropoff travel + service time


@dataclass
class Driver:
    """Represents a volunteer driver with vehicle capacity and availability."""
    driver_id: int
    capacity: int
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    avail_start: int        # minutes since midnight
    avail_end: int          # minutes since midnight


def _generate_arrival_times(
    rng: np.random.Generator,
    n_orders: int,
    regime: str,
    day_start: int = 480,
    day_end: int = 930,
) -> np.ndarray:
    """Generate synthetic order arrival timestamps (minutes) for quiet vs. busy regimes."""
    if regime == "quiet":
        # Uniform spread across the day with low concurrency
        arrivals = rng.uniform(day_start, day_end, size=n_orders)
    elif regime == "busy":
        # Concentrated rush-hour spikes (11:00-12:30 and 14:30-16:00)
        n_spike1 = int(n_orders * 0.45)
        n_spike2 = int(n_orders * 0.40)
        n_bg = n_orders - n_spike1 - n_spike2
        s1 = rng.normal(loc=690, scale=22, size=n_spike1)   # ~11:30
        s2 = rng.normal(loc=885, scale=22, size=n_spike2)   # ~14:45
        bg = rng.uniform(day_start, day_end, size=n_bg)
        arrivals = np.concatenate([s1, s2, bg])
    else:
        # Default "mixed" regime: moderate lunch & afternoon peaks + background
        n_spike1 = int(n_orders * 0.35)
        n_spike2 = int(n_orders * 0.30)
        n_bg = n_orders - n_spike1 - n_spike2
        s1 = rng.normal(loc=690, scale=35, size=n_spike1)
        s2 = rng.normal(loc=870, scale=35, size=n_spike2)
        bg = rng.uniform(day_start, day_end, size=n_bg)
        arrivals = np.concatenate([s1, s2, bg])

    arrivals = np.clip(np.round(arrivals), day_start, day_end).astype(int)
    arrivals.sort()
    return arrivals


def load_foodgo_scenario(
    n_orders: int = 100,
    n_drivers: int = 20,
    seed: int = 42,
    regime: str = "mixed",
    speed_kmh: float = 40.0,
    service_min: int = 4,
    data_dir: str | None = None,
) -> Tuple[List[Order], List[Driver], float]:
    """Load FoodGo CSVs, sample (n_orders, n_drivers), and attach synthetic dynamics.

    Returns:
        orders: Sorted list of Order objects.
        drivers: List of Driver objects.
        speed_km_per_min: Travel speed used for distance-to-time conversion.
    """
    if data_dir is None:
        data_dir = resource_path("data")

    orders_path = os.path.join(data_dir, "foodgo-orders.csv")
    vols_path = os.path.join(data_dir, "foodgo-volunteers.csv")

    with open(orders_path, "r", encoding="utf-8") as f:
        raw_orders = list(csv.DictReader(f))
    with open(vols_path, "r", encoding="utf-8") as f:
        raw_vols = list(csv.DictReader(f))

    rng = np.random.default_rng(seed)
    speed_km_per_min = speed_kmh / 60.0

    # Stratified sampling of drivers across shift windows so all day parts have coverage
    n_drivers = min(n_drivers, len(raw_vols))
    if n_drivers == len(raw_vols):
        driver_indices = np.arange(len(raw_vols))
    else:
        by_shift: dict[str, list[int]] = {}
        for i, v in enumerate(raw_vols):
            by_shift.setdefault(v["Availability"], []).append(i)
        chosen: list[int] = []
        shift_keys = sorted(by_shift.keys())
        for k_idx, sk in enumerate(shift_keys):
            pool = by_shift[sk]
            quota = max(1, round(n_drivers * len(pool) / len(raw_vols)))
            if k_idx == len(shift_keys) - 1:
                quota = max(0, n_drivers - len(chosen))
            quota = min(quota, len(pool), n_drivers - len(chosen))
            if quota > 0:
                chosen.extend(rng.choice(pool, size=quota, replace=False).tolist())
        driver_indices = np.array(sorted(chosen[:n_drivers]))

    drivers: List[Driver] = []
    for idx in sorted(driver_indices):
        row = raw_vols[idx]
        avail_list = json.loads(row["Availability"])
        a_start = hhmm_to_minutes(avail_list[0][0])
        a_end = hhmm_to_minutes(avail_list[0][1])
        drivers.append(
            Driver(
                driver_id=int(row["VolunteerID"]),
                capacity=int(row["Capacity"]),
                start_lat=float(row["S-Lat"]),
                start_lon=float(row["S-Lon"]),
                end_lat=float(row["E-Lat"]),
                end_lon=float(row["E-Lon"]),
                avail_start=a_start,
                avail_end=a_end,
            )
        )

    # Sample orders
    n_orders = min(n_orders, len(raw_orders))
    order_indices = rng.choice(len(raw_orders), size=n_orders, replace=False)
    arrivals = _generate_arrival_times(rng, n_orders, regime=regime, day_start=480, day_end=960)

    orders: List[Order] = []
    for i, idx in enumerate(order_indices):
        row = raw_orders[idx]
        p_lat = float(row["P-Lat"])
        p_lon = float(row["P-Lon"])
        d_lat = float(row["D-Lat"])
        d_lon = float(row["D-Lon"])
        trip_km = haversine_km(p_lat, p_lon, d_lat, d_lon)
        trip_minutes = max(1, int(math.ceil(trip_km / speed_km_per_min)) + service_min)

        perishable = row["Perishable"].strip().lower() == "true"
        arr = int(arrivals[i])
        if perishable:
            # Tight freshness window: trip_minutes + slack (30..60 min)
            slack = int(rng.integers(30, 61))
        else:
            # Non-perishable window: trip_minutes + slack (75..150 min)
            slack = int(rng.integers(75, 151))
        deadline = min(1080, arr + trip_minutes + slack)

        orders.append(
            Order(
                order_id=int(row["RequestID"]),
                quantity=int(row["Quantity"]),
                perishable=perishable,
                p_lat=p_lat,
                p_lon=p_lon,
                d_lat=d_lat,
                d_lon=d_lon,
                arrival_time=arr,
                deadline=deadline,
                trip_km=trip_km,
                trip_minutes=trip_minutes,
            )
        )

    return orders, drivers, speed_km_per_min
