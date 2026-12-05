"""Google OR-Tools CP-SAT offline upper-bound oracle (full future knowledge).

Author: Sultan Sakyp
Module: Environment & CP-SAT Oracle
"""

from __future__ import annotations

import math
from typing import Dict

from ortools.sat.python import cp_model

from env.data_loader import haversine_km, load_foodgo_scenario


def solve_cpsat_oracle(
    n_orders: int = 20,
    n_drivers: int = 5,
    seed: int = 42,
    regime: str = "mixed",
    time_limit_sec: float = 30.0,
    fresh_penalty: float = -15.0,
    km_penalty: float = -0.05,
    data_dir: str | None = None,
) -> Dict[str, float]:
    """Solve the offline deterministic dispatch problem with full future knowledge.

    Models each order as an optional assignment to one feasible driver, enforcing
    capacity, arrival/deadline time windows, and non-overlapping driver intervals
    (including approximate repositioning travel time).
    """
    orders, drivers, speed = load_foodgo_scenario(
        n_orders=n_orders,
        n_drivers=n_drivers,
        seed=seed,
        regime=regime,
        data_dir=data_dir,
    )

    model = cp_model.CpModel()
    x = {}  # (o_idx, d_idx) -> BoolVar
    start_vars = {}
    end_vars = {}
    driver_intervals = {d_idx: [] for d_idx in range(len(drivers))}

    # Scale float weights to integers for CP-SAT objective
    SCALE = 100
    obj_terms = []

    for o_idx, order in enumerate(orders):
        assigned_to_any = []
        for d_idx, driver in enumerate(drivers):
            if driver.capacity < order.quantity:
                continue
            # Approximate pickup distance from driver's shift start (and upper-bound repositioning)
            pickup_km = haversine_km(driver.start_lat, driver.start_lon, order.p_lat, order.p_lon)
            pickup_min = max(1, int(math.ceil(pickup_km / speed)))
            earliest_start = max(order.arrival_time, driver.avail_start)
            latest_end = min(order.deadline, driver.avail_end)
            duration = pickup_min + order.trip_minutes

            if earliest_start + duration > latest_end:
                continue

            var = model.NewBoolVar(f"x_{o_idx}_{d_idx}")
            s_var = model.NewIntVar(earliest_start, latest_end - duration, f"s_{o_idx}_{d_idx}")
            e_var = model.NewIntVar(earliest_start + duration, latest_end, f"e_{o_idx}_{d_idx}")
            iv = model.NewOptionalIntervalVar(s_var, duration, e_var, var, f"iv_{o_idx}_{d_idx}")

            x[(o_idx, d_idx)] = var
            start_vars[(o_idx, d_idx)] = s_var
            end_vars[(o_idx, d_idx)] = e_var
            driver_intervals[d_idx].append(iv)
            assigned_to_any.append(var)

            total_km = pickup_km + order.trip_km
            reward_score = int(round((order.quantity + km_penalty * total_km) * SCALE))
            obj_terms.append(reward_score * var)

        if assigned_to_any:
            model.Add(sum(assigned_to_any) <= 1)
            # Penalty if not delivered
            miss_pen = int(round((fresh_penalty if order.perishable else -2.0) * SCALE))
            unassigned = model.NewBoolVar(f"miss_{o_idx}")
            model.Add(sum(assigned_to_any) + unassigned == 1)
            obj_terms.append(miss_pen * unassigned)

    for d_idx, ivs in driver_intervals.items():
        if len(ivs) > 1:
            model.AddNoOverlap(ivs)

    model.Maximize(sum(obj_terms))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_sec
    solver.parameters.num_search_workers = 4
    status = solver.Solve(model)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {
            "fresh_on_time_pct": 0.0,
            "food_wasted_units": float(sum(o.quantity for o in orders)),
            "avg_delivery_time_min": 0.0,
            "km_per_unit": 0.0,
            "overall_delivered_pct": 0.0,
            "total_delivered_units": 0.0,
            "solver_status": "INFEASIBLE",
        }

    fresh_total = sum(1 for o in orders if o.perishable)
    fresh_del = 0
    delivered_count = 0
    delivered_units = 0
    wasted_units = 0
    total_del_time = 0.0
    total_km = 0.0

    for o_idx, order in enumerate(orders):
        served = False
        for d_idx, driver in enumerate(drivers):
            if (o_idx, d_idx) in x and solver.Value(x[(o_idx, d_idx)]) == 1:
                served = True
                delivered_count += 1
                delivered_units += order.quantity
                if order.perishable:
                    fresh_del += 1
                end_t = solver.Value(end_vars[(o_idx, d_idx)])
                total_del_time += end_t - order.arrival_time
                pickup_km = haversine_km(driver.start_lat, driver.start_lon, order.p_lat, order.p_lon)
                total_km += pickup_km + order.trip_km
                break
        if not served:
            wasted_units += order.quantity

    fresh_pct = 100.0 * fresh_del / fresh_total if fresh_total else 100.0
    avg_del = total_del_time / delivered_count if delivered_count else 0.0
    km_per_unit = total_km / max(1, delivered_units)
    overall_pct = 100.0 * delivered_count / max(1, len(orders))

    return {
        "fresh_on_time_pct": round(fresh_pct, 2),
        "food_wasted_units": float(wasted_units),
        "avg_delivery_time_min": round(avg_del, 2),
        "km_per_unit": round(km_per_unit, 2),
        "overall_delivered_pct": round(overall_pct, 2),
        "total_delivered_units": float(delivered_units),
        "solver_status": "OPTIMAL" if status == cp_model.OPTIMAL else "FEASIBLE",
    }
