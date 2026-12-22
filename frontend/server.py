"""Lightweight local web server for interactive Food Rescue Dispatch visualization.

Run:
    .venv/bin/python frontend/server.py
Then open http://127.0.0.1:8080 in your browser.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import re
import sys
import threading
import time
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import numpy as np

# Ensure project root is on sys.path
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from agents.dqn import DQNAgent
from agents.q_learning import TabularQLearningAgent
from baselines.heuristics import get_baseline_policy
from env.conditions import (
    BREAKDOWN_REPAIR_MIN,
    DOWNTOWN,
    DOWNTOWN_RADIUS_KM,
    RUSH_WINDOWS,
    TRAFFIC_SLOWDOWN,
    WEATHER_SLOWDOWN,
    ZONE_DELAY_MIN,
    ConditionSettings,
    DayConditions,
    TripOutcome,
    Weather,
)
from env.cpsat_oracle import solve_cpsat_oracle
from env.data_loader import resource_path
from env.food_rescue_env import BASE_PAIR_FEATURES, FoodRescueEnv, TripLog
from frontend.map_tiles import TileCache, TileCoordinate, TileUnavailableError
from frontend.road_routes import RoadRouter, RoutingUnavailableError, parse_trips


_MODEL_CACHE: Dict[str, Any] = {}
_MODEL_LOCK = threading.Lock()
_RESEARCH_CACHE: Optional[Dict[str, Any]] = None
_LIVE_TRAINED_STATE: Dict[str, Any] = {"agent": None, "meta": None}

LOGGER = logging.getLogger(__name__)
SIMULATE_ENDPOINT = "/api/simulate"
WHATIF_ENDPOINT = "/api/whatif"
BENCHMARK_ENDPOINT = "/api/benchmark"
RESEARCH_ENDPOINT = "/api/research"
TRAIN_STREAM_ENDPOINT = "/api/train_stream"
LIVE_AGENT_ENDPOINT = "/api/live_agent"
ROUTES_ENDPOINT = "/api/routes"

BASELINE_POLICY = "nearest"
ALLOWED_POLICIES = frozenset(
    {"dqn", "dqn_original", "dqn_no_fresh", "dqn_no_spoil", "q_learning", "nearest", "fcfs", "random", "live_trained"}
)
DQN_POLICIES = frozenset({"dqn", "dqn_original", "dqn_no_fresh", "dqn_no_spoil"})

ROUTE_CACHE_PATH = Path(ROOT_DIR) / ".cache" / "road_routes.json"
_ROAD_ROUTER = RoadRouter(ROUTE_CACHE_PATH)
TILES_PATH_PATTERN = re.compile(r"^/tiles/(\d+)/(\d+)/(\d+)\.png$")
TILE_CACHE_DIR = Path(ROOT_DIR) / ".cache" / "tiles"
TILE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60
_TILE_CACHE = TileCache(TILE_CACHE_DIR)
MAX_CPSAT_ORDERS = 100
IDEAL_MODE = "ideal"
REALISTIC_MODE = "realistic"
AUTO_WEATHER = "auto"
CONDITION_FIELD_PREFIX = "cond_"
CPSAT_IDEAL_ONLY = {"skipped": True, "reason": "CP-SAT is available in ideal conditions only."}


def _parse_conditions(fields: Mapping[str, object]) -> ConditionSettings | None:
    mode = str(fields.get("mode", IDEAL_MODE)).lower()
    if mode == IDEAL_MODE:
        return None
    if mode != REALISTIC_MODE:
        raise ValueError(f"unknown mode '{mode}'")
    weather = str(fields.get("weather", AUTO_WEATHER)).lower()
    enabled = {
        name: str(fields.get(f"{CONDITION_FIELD_PREFIX}{name}", "1")).lower() in ("1", "true", "on")
        for name in ConditionSettings.names()
    }
    return ConditionSettings(
        **enabled, forced_weather=None if weather == AUTO_WEATHER else Weather(weather)
    )


def _match_conditions_to_policy(
    policy: object, conditions: ConditionSettings | None
) -> ConditionSettings | None:
    needs_condition_features = getattr(policy, "pair_feat_dim", BASE_PAIR_FEATURES) > BASE_PAIR_FEATURES
    return ConditionSettings.only() if conditions is None and needs_condition_features else conditions


def _describe_day(day: DayConditions | None) -> Dict[str, object] | None:
    if day is None:
        return None
    return {
        "enabled": list(day.settings.enabled_names()),
        "weather": [
            {
                "start": block.start,
                "end": block.end,
                "kind": block.weather.value,
                "slowdown_pct": round(100 * WEATHER_SLOWDOWN[block.weather]),
            }
            for block in day.weather_blocks
        ],
        "zones": [
            {
                "lat": zone.lat,
                "lon": zone.lon,
                "radius_km": round(zone.radius_km, 2),
                "start": zone.start,
                "end": zone.end,
            }
            for zone in day.zones
        ],
        "zone_delay_min": ZONE_DELAY_MIN,
        "traffic": _describe_traffic() if day.settings.traffic else None,
    }


def _describe_traffic() -> Dict[str, object]:
    lat, lon = DOWNTOWN
    return {
        "lat": lat,
        "lon": lon,
        "radius_km": DOWNTOWN_RADIUS_KM,
        "slowdown_pct": round(100 * TRAFFIC_SLOWDOWN),
        "windows": [{"start": start, "end": end} for start, end in RUSH_WINDOWS],
    }


def _describe_delays(trip: TripLog) -> Dict[str, int]:
    return {
        "weather": trip.delays.weather_min,
        "traffic": trip.delays.traffic_min,
        "construction": trip.delays.construction_min,
        "parking": trip.delays.parking_min,
        "refuel": trip.refuel_min,
    }


def _describe_driver_profile(day: DayConditions | None, driver_id: int) -> Dict[str, object]:
    if day is None:
        return {}
    profile = day.profiles[driver_id]
    return {
        "experience_years": profile.experience_years,
        "vehicle": profile.vehicle.value,
        "starting_fuel_km": round(profile.starting_fuel_km),
    }


def _list_trip_incidents(trip: TripLog, decision_id: int) -> List[Dict[str, object]]:
    departed_pickup = trip.pickup_time if trip.pickup_time is not None else trip.end_time
    candidates = (
        ("refuel", trip.start_time, trip.refuel_min),
        ("pickup_delay", departed_pickup - trip.incidents.pickup_delay_min, trip.incidents.pickup_delay_min),
        ("police", departed_pickup, trip.incidents.police_min),
        ("breakdown", trip.end_time, BREAKDOWN_REPAIR_MIN if trip.outcome is TripOutcome.BREAKDOWN else 0),
        ("late", trip.end_time, 1 if trip.outcome is TripOutcome.LATE else 0),
    )
    return [
        {
            "kind": kind,
            "time": time_min,
            "minutes": minutes,
            "driver_id": trip.driver_id,
            "order_id": trip.order_id,
            "decision_id": decision_id,
        }
        for kind, time_min, minutes in candidates
        if minutes > 0
    ]


def _compute_gini(values: List[int | float]) -> float:
    """Compute Gini inequality index in [0, 1] (0 = perfectly equal workload)."""
    if not values:
        return 0.0
    arr = np.sort(np.asarray(values, dtype=np.float64))
    total = float(arr.sum())
    if total <= 0.0:
        return 0.0
    n = len(arr)
    idx = np.arange(1, n + 1, dtype=np.float64)
    return round(float((2.0 * np.sum(idx * arr)) / (n * total) - (n + 1.0) / n), 3)


def _load_dqn(orders: int, variant: str = "dqn", conditions: ConditionSettings | None = None) -> DQNAgent:
    if variant == "dqn_no_fresh":
        ckpt_name = "dqn_100_no_fresh_feat.pt"
    elif variant == "dqn_no_spoil":
        ckpt_name = "dqn_100_no_spoil_pen.pt"
    else:
        original_name = "dqn_500.pt" if orders >= 300 else "dqn_100.pt"
        ckpt_name = "dqn_realistic.pt" if variant == "dqn" and conditions is not None else original_name
    with _MODEL_LOCK:
        if ckpt_name not in _MODEL_CACHE:
            _MODEL_CACHE[ckpt_name] = DQNAgent.load(resource_path(os.path.join("checkpoints", ckpt_name)))
        return _MODEL_CACHE[ckpt_name]


def _load_q_table() -> TabularQLearningAgent:
    with _MODEL_LOCK:
        if "q_table" not in _MODEL_CACHE:
            _MODEL_CACHE["q_table"] = TabularQLearningAgent.load(
                resource_path(os.path.join("checkpoints", "q_table_20.pkl"))
            )
        return _MODEL_CACHE["q_table"]


def _resolve_policy(
    policy_name: str, orders: int, seed: int, conditions: ConditionSettings | None = None
) -> Tuple[Any, str, bool]:
    """Return (policy_object, inference_method, include_freshness_feature)."""
    if policy_name in DQN_POLICIES:
        inc_fresh = policy_name != "dqn_no_fresh"
        return _load_dqn(orders, policy_name, conditions), "dqn", inc_fresh
    if policy_name == "q_learning":
        return _load_q_table(), "q_learning", True
    if policy_name == "live_trained":
        with _MODEL_LOCK:
            agent = _LIVE_TRAINED_STATE["agent"]
            meta = _LIVE_TRAINED_STATE["meta"]
        if agent is None or meta is None:
            raise ValueError("No live-trained agent yet. Train one in Arena & Lab -> Live Training first.")
        method = "dqn" if meta["algo"] == "dqn" else "q_learning"
        return agent, method, True
    return get_baseline_policy(policy_name, seed=seed), "heuristic", True


def _eval_q_values(
    method: str,
    policy: Any,
    pair_features: np.ndarray,
    global_features: np.ndarray,
    action_mask: np.ndarray,
    k: int,
) -> Tuple[int, Optional[np.ndarray], Optional[Dict[str, int]], float]:
    """Evaluate Q-values for DQN or Tabular Q-Learning and return (action, q_arr, discrete_state, margin)."""
    valid_actions = [a for a in range(k + 1) if action_mask[a] == 1]
    discrete_state: Optional[Dict[str, int]] = None

    if method == "dqn":
        q_vals_arr = policy.q_values(pair_features, global_features).astype(np.float64)
    elif method == "q_learning":
        obs = {
            "pair_features": pair_features,
            "global_features": global_features,
            "action_mask": action_mask,
        }
        state = TabularQLearningAgent.discretize_state(obs, k)
        discrete_state = {
            "has_driver": int(state[0]),
            "dist_bin": int(state[1]),
            "is_fresh": int(state[2]),
            "other_fresh": int(state[3]),
            "is_rush": int(state[4]),
            "free_bin": int(state[5]),
            "slack_bin": int(state[6]),
        }
        raw_q = policy.q_table[state]
        q_vals_arr = np.full(k + 1, 2.0, dtype=np.float64)
        copy_slots = min(k, len(raw_q) - 1)
        q_vals_arr[:copy_slots] = raw_q[:copy_slots]
        q_vals_arr[k] = raw_q[-1]
    else:
        return k, None, None, 0.0

    if not valid_actions:
        return k, q_vals_arr, discrete_state, 0.0

    masked_q = np.full(k + 1, -1e9, dtype=np.float64)
    for a in valid_actions:
        masked_q[a] = q_vals_arr[a]
    action = int(np.argmax(masked_q))

    valid_scores = sorted([float(q_vals_arr[a]) for a in valid_actions], reverse=True)
    margin = round(valid_scores[0] - valid_scores[1], 3) if len(valid_scores) >= 2 else 0.0
    return action, q_vals_arr, discrete_state, margin


def _select_action_with_xai(
    policy_name: str,
    policy: Any,
    method: str,
    obs: Dict[str, np.ndarray],
    env: FoodRescueEnv,
) -> Tuple[int, Optional[Dict[str, Any]]]:
    """Select an action safely for any k and return explainability metadata + obs snapshot."""
    mask = obs["action_mask"]
    k = env.k
    if not env.has_actionable or not env.pending_indices:
        return k, None

    curr_rec = env.order_records[env.pending_indices[0]]
    order = curr_rec.order
    glob = obs["global_features"]
    free_drivers = sum(
        1
        for ds in env.driver_states
        if ds.free_at <= env.current_time
        and ds.cooldown_until <= env.current_time
        and ds.driver.avail_start <= env.current_time <= ds.driver.avail_end
        and (env.max_trips_per_driver <= 0 or ds.assigned_orders < env.max_trips_per_driver)
    )
    slack_min = max(0, order.deadline - (env.current_time + order.trip_minutes))
    context = {
        "is_rush": bool(glob[1] > 0.5),
        "other_fresh_waiting": bool(glob[2] > 0.5),
        "free_drivers": free_drivers,
        "total_drivers": len(env.driver_states),
        "free_ratio": round(float(glob[3]), 2),
        "slack_min": int(slack_min),
        "wait_count": int(curr_rec.wait_count),
    }

    q_vals_arr: Optional[np.ndarray] = None
    discrete_state: Optional[Dict[str, int]] = None
    reason: Optional[str] = None
    q_margin: float = 0.0

    if method in ("dqn", "q_learning"):
        action, q_vals_arr, discrete_state, q_margin = _eval_q_values(
            method, policy, obs["pair_features"], obs["global_features"], mask, k
        )
    else:
        action = int(policy.select_action(obs, env))
        if policy_name == "nearest":
            reason = "Greedy rule: always picks slot 0 (closest feasible driver)."
        elif policy_name == "fcfs":
            reason = "First-Come-First-Served: picks the driver who became free earliest."
        else:
            reason = "Uniformly random choice among feasible nearby drivers."

    candidates: List[Dict[str, Any]] = []
    for slot, (d_idx, pickup_km, total_min) in enumerate(env.current_candidates):
        ds = env.driver_states[d_idx]
        condition_details = (
            {
                "breakdown_risk": round(env.plan_trip(ds, order).breakdown_risk, 3),
                "fuel_km": round(ds.fuel_km),
                **_describe_driver_profile(env.day, ds.driver.driver_id),
            }
            if env.day is not None
            else {}
        )
        candidates.append(
            {
                "slot": slot,
                "driver_id": ds.driver.driver_id,
                "pickup_km": round(float(pickup_km), 2),
                "total_min": int(total_min),
                "lat": ds.lat,
                "lon": ds.lon,
                "cap": ds.driver.capacity,
                "q_value": round(float(q_vals_arr[slot]), 3) if q_vals_arr is not None else None,
                **condition_details,
            }
        )

    wait_allowed = bool(mask[k] == 1)
    wait_q = round(float(q_vals_arr[k]), 3) if (q_vals_arr is not None and wait_allowed) else None

    obs_snapshot = None
    if method in ("dqn", "q_learning"):
        obs_snapshot = {
            "k": int(k),
            "pair_features": [[round(float(v), 4) for v in row] for row in obs["pair_features"]],
            "global_features": [round(float(v), 4) for v in obs["global_features"]],
            "action_mask": [int(v) for v in mask],
            "order_fresh": bool(order.perishable),
            "is_rush": bool(glob[1] > 0.5),
            "other_fresh": bool(glob[2] > 0.5),
            "free_ratio": round(float(glob[3]), 3),
            "slack_min": int(slack_min),
            "n_candidates": len(candidates),
        }

    xai = {
        "method": method,
        "policy": policy_name,
        "chosen_slot": action,
        "q_margin": q_margin,
        "candidates": candidates,
        "wait_allowed": wait_allowed,
        "wait_q": wait_q,
        "context": context,
        "discrete_state": discrete_state,
        "reason": reason,
        "obs_snapshot": obs_snapshot,
    }
    return action, xai


def _simulate_trace(
    policy_name: str,
    orders: int,
    drivers: int,
    k: int,
    fresh_penalty: float,
    reject_prob: float,
    regime: str,
    seed: int,
    max_trips: int = 0,
    conditions: ConditionSettings | None = None,
) -> Dict[str, Any]:
    policy, method, include_freshness_feature = _resolve_policy(policy_name, orders, seed, conditions)
    env = FoodRescueEnv(
        n_orders=orders,
        n_drivers=drivers,
        k=k,
        fresh_penalty=fresh_penalty,
        reject_prob=reject_prob,
        regime=regime,
        seed=seed,
        include_freshness_feature=include_freshness_feature,
        max_trips_per_driver=max_trips,
        conditions=_match_conditions_to_policy(policy, conditions),
    )
    obs, _ = env.reset(seed=seed)
    shown_day = env.day if conditions is not None else None

    orders_meta = [
        {
            "id": o.order_id,
            "qty": o.quantity,
            "fresh": o.perishable,
            "p_lat": o.p_lat,
            "p_lon": o.p_lon,
            "d_lat": o.d_lat,
            "d_lon": o.d_lon,
            "arrival": o.arrival_time,
            "deadline": o.deadline,
        }
        for o in env.orders
    ]
    drivers_meta = [
        {
            "id": d.driver_id,
            "cap": d.capacity,
            "s_lat": d.start_lat,
            "s_lon": d.start_lon,
            "avail_start": d.avail_start,
            "avail_end": d.avail_end,
            **_describe_driver_profile(shown_day, d.driver_id),
        }
        for d in env.drivers
    ]

    trips: List[Dict[str, Any]] = []
    decision_events: List[Dict[str, Any]] = []
    wait_intervals: List[Dict[str, Any]] = []
    rejection_events: List[Dict[str, Any]] = []
    action_breakdown = {
        "fresh": {"nearest": 0, "alt_driver": 0, "defer": 0, "rejected": 0},
        "non_fresh": {"nearest": 0, "alt_driver": 0, "defer": 0, "rejected": 0},
    }
    incident_events: List[Dict[str, object]] = []

    done = False
    decision_seq = 0
    total_reward = 0.0
    while not done:
        t_now = env.current_time
        curr_rec = (
            env.order_records[env.pending_indices[0]]
            if (env.has_actionable and env.pending_indices)
            else None
        )
        action, xai = _select_action_with_xai(policy_name, policy, method, obs, env)
        cand_driver_id = None
        cand_driver_loc: Optional[Tuple[float, float]] = None
        if curr_rec is not None and 0 <= action < len(env.current_candidates):
            cand_idx = env.current_candidates[action][0]
            cand_ds = env.driver_states[cand_idx]
            cand_driver_id = cand_ds.driver.driver_id
            cand_driver_loc = (cand_ds.lat, cand_ds.lon)

        obs, r, term, trunc, _ = env.step(action)
        total_reward += r
        done = term or trunc

        dispatched_order = None
        if len(env.trip_log) > len(trips):
            trip = env.trip_log[-1]
            dispatched_order = trip.order_id
            pickup = trip.pickup if trip.pickup_time is not None else trip.end
            trips.append(
                {
                    "trip_id": len(trips),
                    "driver_id": trip.driver_id,
                    "order_id": trip.order_id,
                    "fresh": curr_rec.order.perishable,
                    "qty": curr_rec.order.quantity,
                    "start_time": trip.start_time,
                    "pickup_time": trip.pickup_time if trip.pickup_time is not None else trip.end_time,
                    "end_time": trip.end_time,
                    "s_lat": trip.start[0],
                    "s_lon": trip.start[1],
                    "p_lat": pickup[0],
                    "p_lon": pickup[1],
                    "d_lat": trip.end[0],
                    "d_lon": trip.end[1],
                    "outcome": trip.outcome.value,
                    "has_picked_up": trip.pickup_time is not None,
                    "delays": _describe_delays(trip),
                }
            )
            incident_events.extend(_list_trip_incidents(trip, decision_seq))

        if curr_rec is not None:
            bucket_key = "fresh" if curr_rec.order.perishable else "non_fresh"
            if action == env.k:
                action_type = "defer"
                wait_intervals.append(
                    {
                        "order_id": curr_rec.order.order_id,
                        "start": t_now,
                        "end": t_now + env.wait_step,
                    }
                )
                chosen_driver_id = None
            elif dispatched_order is not None:
                action_type = "nearest" if action == 0 else "alt_driver"
                chosen_driver_id = cand_driver_id
            else:
                action_type = "rejected"
                chosen_driver_id = cand_driver_id
                if cand_driver_id is not None and cand_driver_loc is not None:
                    rejection_events.append(
                        {
                            "time": t_now,
                            "until": t_now + 5,
                            "driver_id": cand_driver_id,
                            "order_id": curr_rec.order.order_id,
                            "lat": cand_driver_loc[0],
                            "lon": cand_driver_loc[1],
                        }
                    )

            action_breakdown[bucket_key][action_type] += 1
            decision_events.append(
                {
                    "id": decision_seq,
                    "time": t_now,
                    "order_id": curr_rec.order.order_id,
                    "fresh": curr_rec.order.perishable,
                    "qty": curr_rec.order.quantity,
                    "action_type": action_type,
                    "driver_id": chosen_driver_id,
                    "xai": xai,
                }
            )
            decision_seq += 1

    order_outcomes = {
        rec.order.order_id: {
            "status": rec.status,
            "delivery_time": rec.delivery_time,
            "driver_id": rec.assigned_driver_id,
            "deadline": rec.order.deadline,
            "expire_time": rec.order.deadline
            if rec.delivery_time is not None and rec.delivery_time > rec.order.deadline
            else rec.order.deadline - rec.order.trip_minutes + 1,
        }
        for rec in env.order_records
    }

    fresh_by_driver: Dict[int, int] = {}
    for rec in env.order_records:
        if rec.status == "delivered" and rec.order.perishable and rec.assigned_driver_id is not None:
            fresh_by_driver[rec.assigned_driver_id] = fresh_by_driver.get(rec.assigned_driver_id, 0) + 1

    driver_workload = sorted(
        [
            {
                "driver_id": ds.driver.driver_id,
                "orders": ds.assigned_orders,
                "fresh_orders": fresh_by_driver.get(ds.driver.driver_id, 0),
                "km": round(ds.total_km, 1),
                "cap": ds.driver.capacity,
            }
            for ds in env.driver_states
        ],
        key=lambda row: (-row["orders"], row["driver_id"]),
    )

    metrics = env.compute_metrics()
    metrics["episode_reward"] = round(total_reward, 2)
    metrics["workload_gini"] = _compute_gini([row["orders"] for row in driver_workload])
    metrics["max_driver_trips"] = max((row["orders"] for row in driver_workload), default=0)

    return {
        "policy": policy_name,
        "regime": regime,
        "max_trips": max_trips,
        "metrics": metrics,
        "orders": orders_meta,
        "drivers": drivers_meta,
        "trips": trips,
        "outcomes": order_outcomes,
        "wait_intervals": wait_intervals,
        "rejection_events": rejection_events,
        "incident_events": sorted(incident_events, key=lambda event: event["time"]),
        "conditions": _describe_day(shown_day),
        "decision_events": decision_events,
        "action_breakdown": action_breakdown,
        "driver_workload": driver_workload,
    }


def _run_fast_eval(
    policy_name: str,
    orders: int,
    drivers: int,
    k: int,
    fresh_penalty: float,
    reject_prob: float,
    regime: str,
    seed: int,
    max_trips: int = 0,
    conditions: ConditionSettings | None = None,
) -> Dict[str, Any]:
    """Fast episode rollout for the All-Policy Arena (no trace/XAI overhead)."""
    t0 = time.perf_counter()
    policy, method, inc_fresh = _resolve_policy(policy_name, orders, seed, conditions)
    env = FoodRescueEnv(
        n_orders=orders,
        n_drivers=drivers,
        k=k,
        fresh_penalty=fresh_penalty,
        reject_prob=reject_prob,
        regime=regime,
        seed=seed,
        include_freshness_feature=inc_fresh,
        max_trips_per_driver=max_trips,
        conditions=_match_conditions_to_policy(policy, conditions),
    )
    obs, _ = env.reset(seed=seed)
    done = False
    total_reward = 0.0
    while not done:
        if method in ("dqn", "q_learning"):
            action, _, _, _ = _eval_q_values(
                method, policy, obs["pair_features"], obs["global_features"], obs["action_mask"], env.k
            )
        else:
            action = int(policy.select_action(obs, env))
        obs, r, term, trunc, _ = env.step(action)
        total_reward += r
        done = term or trunc

    metrics = env.compute_metrics()
    counts = [ds.assigned_orders for ds in env.driver_states]
    tot_acts = max(1, sum(env.action_counts))
    metrics["episode_reward"] = round(total_reward, 2)
    metrics["workload_gini"] = _compute_gini(counts)
    metrics["max_driver_trips"] = max(counts, default=0)
    metrics["slot0_pct"] = round(100.0 * env.action_counts[0] / tot_acts, 1)
    metrics["alt_driver_pct"] = round(100.0 * sum(env.action_counts[1:k]) / tot_acts, 1)
    metrics["wait_pct"] = round(100.0 * env.action_counts[k] / tot_acts, 1)
    metrics["runtime_ms"] = round((time.perf_counter() - t0) * 1000.0, 1)
    return metrics


def _compute_whatif(body: Dict[str, Any]) -> Dict[str, Any]:
    """Run live counterfactual forward pass on DQN or Tabular Q-Learning."""
    policy_name = str(body.get("policy", "dqn")).lower()
    orders = int(body.get("orders", 100))
    snap = body.get("obs_snapshot")
    overrides = body.get("overrides") or {}
    if not isinstance(snap, dict):
        raise ValueError("Missing obs_snapshot for counterfactual inference.")

    has_condition_features = len(snap["pair_features"][0]) > BASE_PAIR_FEATURES
    policy, method, inc_fresh = _resolve_policy(
        policy_name, orders, seed=42, conditions=ConditionSettings() if has_condition_features else None
    )
    if method not in ("dqn", "q_learning"):
        raise ValueError("Counterfactual Q-value lab is available for DQN and Tabular Q-Learning.")

    k = int(snap["k"])
    orig_pf = np.asarray(snap["pair_features"], dtype=np.float32)
    orig_gf = np.asarray(snap["global_features"], dtype=np.float32)
    mask = np.asarray(snap["action_mask"], dtype=np.int8)
    n_cands = int(snap.get("n_candidates", int(np.sum(mask[:k]))))

    orig_action, orig_q, orig_discrete, orig_margin = _eval_q_values(method, policy, orig_pf, orig_gf, mask, k)

    mod_pf = orig_pf.copy()
    mod_gf = orig_gf.copy()

    is_fresh = bool(overrides.get("is_fresh", snap.get("order_fresh", True)))
    is_rush = bool(overrides.get("is_rush", snap.get("is_rush", False)))
    other_fresh = bool(overrides.get("other_fresh", snap.get("other_fresh", False)))
    free_ratio = float(overrides.get("free_ratio", snap.get("free_ratio", 0.5)))
    slack_min = float(overrides.get("slack_min", snap.get("slack_min", 45.0)))
    dist_scale = float(overrides.get("dist_scale", 1.0))

    fresh_feat_val = 1.0 if (is_fresh and inc_fresh) else 0.0
    other_fresh_val = 1.0 if (other_fresh and inc_fresh) else 0.0
    mod_gf[1] = 1.0 if is_rush else 0.0
    mod_gf[2] = other_fresh_val
    mod_gf[3] = float(np.clip(free_ratio, 0.0, 1.0))
    mod_gf[4] = fresh_feat_val
    mod_gf[5] = float(np.clip(slack_min / 120.0, 0.0, 2.0))

    orig_slack_min = max(1.0, float(snap.get("slack_min", 45.0)))
    slack_delta_min = slack_min - orig_slack_min
    for slot in range(min(n_cands, k)):
        mod_pf[slot, 0] = float(np.clip(orig_pf[slot, 0] * dist_scale, 0.0, 2.0))
        mod_pf[slot, 2] = float(np.clip((orig_pf[slot, 2] * 60.0 + slack_delta_min) / 60.0, 0.0, 3.0))
        mod_pf[slot, 3] = fresh_feat_val
    if has_condition_features and is_rush != bool(snap.get("is_rush", False)):
        mod_gf[7] = TRAFFIC_SLOWDOWN * 2.0 if is_rush else 0.0

    new_action, new_q, new_discrete, new_margin = _eval_q_values(method, policy, mod_pf, mod_gf, mask, k)

    assert orig_q is not None and new_q is not None
    cand_q = [round(float(new_q[i]), 3) for i in range(n_cands)]
    cand_deltas = [round(float(new_q[i] - orig_q[i]), 3) for i in range(n_cands)]
    wait_allowed = bool(mask[k] == 1)
    wait_q = round(float(new_q[k]), 3) if wait_allowed else None
    wait_delta = round(float(new_q[k] - orig_q[k]), 3) if wait_allowed else None

    return {
        "method": method,
        "policy": policy_name,
        "chosen_slot": new_action,
        "orig_chosen_slot": orig_action,
        "flipped": new_action != orig_action,
        "q_values": cand_q,
        "q_deltas": cand_deltas,
        "wait_q": wait_q,
        "wait_delta": wait_delta,
        "q_margin": new_margin,
        "orig_q_margin": orig_margin,
        "discrete_state": new_discrete,
        "orig_discrete_state": orig_discrete,
        "include_freshness_feature": inc_fresh,
    }


def _read_csv_rows(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    with path.open("r", encoding="utf-8", newline="") as f:
        for raw in csv.DictReader(f):
            parsed: Dict[str, Any] = {}
            for key, val in raw.items():
                if val is None or val == "":
                    parsed[key] = None
                    continue
                try:
                    num = float(val)
                    parsed[key] = int(num) if (num.is_integer() and "." not in val) else round(num, 3)
                except ValueError:
                    parsed[key] = val
            rows.append(parsed)
    return rows


def _load_research_bundle() -> Dict[str, Any]:
    global _RESEARCH_CACHE
    if _RESEARCH_CACHE is not None:
        return _RESEARCH_CACHE
    results_dir = Path(ROOT_DIR) / "results"
    curves_path = results_dir / "training_curves.json"
    curves = json.loads(curves_path.read_text(encoding="utf-8")) if curves_path.exists() else {}
    _RESEARCH_CACHE = {
        "training_curves": curves,
        "summary_30_seeds": _read_csv_rows(results_dir / "summary_30_seeds.csv"),
        "summary_regimes": _read_csv_rows(results_dir / "summary_regimes.csv"),
        "summary_ablation": _read_csv_rows(results_dir / "summary_ablation.csv"),
        "summary_realistic": _read_csv_rows(results_dir / "summary_realistic.csv"),
        "summary_condition_off": _read_csv_rows(results_dir / "summary_condition_off.csv"),
    }
    return _RESEARCH_CACHE


def _parse_simulation_settings(query: Dict[str, List[str]]) -> Dict[str, Any]:
    def read(name: str, default: str) -> str:
        return query.get(name, [default])[0]

    policy_name = read("policy", "dqn").lower()
    baseline_name = read("baseline", BASELINE_POLICY).lower()
    if policy_name not in ALLOWED_POLICIES:
        raise ValueError(f"unknown policy '{policy_name}'")
    if baseline_name not in ALLOWED_POLICIES:
        raise ValueError(f"unknown baseline policy '{baseline_name}'")

    with_cpsat = read("with_cpsat", "0").lower() in ("1", "true", "yes", "on")

    return {
        "policy_name": policy_name,
        "baseline_name": baseline_name,
        "with_cpsat": with_cpsat,
        "orders": max(10, min(500, int(read("orders", "100")))),
        "drivers": max(3, min(50, int(read("drivers", "20")))),
        "k": max(1, min(15, int(read("k", "5")))),
        "fresh_penalty": float(read("fresh_penalty", "-15.0")),
        "reject_prob": max(0.0, min(0.9, float(read("reject_prob", "0.1")))),
        "regime": read("regime", "mixed"),
        "seed": int(read("seed", "42")),
        "max_trips": max(0, min(50, int(read("max_trips", "0")))),
        "conditions": _parse_conditions({name: values[0] for name, values in query.items()}),
    }


class DispatchHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(__file__), **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        # Keep console output crisp during live defense
        if args and str(args[0]).startswith(("GET /api/", "POST /api/")):
            super().log_message(format, *args)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == SIMULATE_ENDPOINT:
            self._handle_simulate(parse_qs(parsed.query))
            return
        if parsed.path == RESEARCH_ENDPOINT:
            self._handle_research()
            return
        if parsed.path == LIVE_AGENT_ENDPOINT:
            with _MODEL_LOCK:
                meta = _LIVE_TRAINED_STATE["meta"]
            self._send_json(HTTPStatus.OK, {"available": meta is not None, "meta": meta})
            return
        if parsed.path == TRAIN_STREAM_ENDPOINT:
            self._handle_train_stream(parse_qs(parsed.query))
            return
        tile_match = TILES_PATH_PATTERN.match(parsed.path)
        if tile_match:
            self._handle_tile(tile_match.groups())
            return

        super().do_GET()

    def end_headers(self) -> None:
        if not self._is_sending_tile:
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    @property
    def _is_sending_tile(self) -> bool:
        return TILES_PATH_PATTERN.match(urlparse(self.path).path) is not None

    def _handle_tile(self, tile_parts: tuple[str, ...]) -> None:
        try:
            coordinate = TileCoordinate.parse(*tile_parts)
        except ValueError as error:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": str(error)})
            return
        try:
            tile = _TILE_CACHE.get_tile(coordinate)
        except TileUnavailableError as error:
            LOGGER.warning("%s", error)
            self.send_error(HTTPStatus.BAD_GATEWAY, "Map tile unavailable")
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(tile)))
        self.send_header("Cache-Control", f"max-age={TILE_MAX_AGE_SECONDS}")
        self.end_headers()
        self.wfile.write(tile)

    def _handle_simulate(self, query: Dict[str, List[str]]) -> None:
        try:
            settings = _parse_simulation_settings(query)
        except ValueError as error:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"A setting has an invalid value: {error}."})
            return

        sim_args = {
            "orders": settings["orders"],
            "drivers": settings["drivers"],
            "k": settings["k"],
            "fresh_penalty": settings["fresh_penalty"],
            "reject_prob": settings["reject_prob"],
            "regime": settings["regime"],
            "seed": settings["seed"],
            "max_trips": settings["max_trips"],
            "conditions": settings["conditions"],
        }
        try:
            selected = _simulate_trace(policy_name=settings["policy_name"], **sim_args)
            baseline = _simulate_trace(policy_name=settings["baseline_name"], **sim_args)
            oracle: Optional[Dict[str, Any]] = None
            if settings["with_cpsat"]:
                if settings["conditions"] is not None:
                    oracle = CPSAT_IDEAL_ONLY
                elif settings["orders"] <= MAX_CPSAT_ORDERS:
                    oracle = solve_cpsat_oracle(
                        n_orders=settings["orders"],
                        n_drivers=settings["drivers"],
                        seed=settings["seed"],
                        regime=settings["regime"],
                        fresh_penalty=settings["fresh_penalty"],
                        time_limit_sec=2.5,
                    )
                else:
                    oracle = {
                        "skipped": True,
                        "reason": f"CP-SAT oracle runs for up to {MAX_CPSAT_ORDERS} orders.",
                    }
            with _MODEL_LOCK:
                live_meta = _LIVE_TRAINED_STATE["meta"]
            traces = {
                "selected": selected,
                "baseline": baseline,
                "oracle": oracle,
                "live_agent": live_meta,
            }
        except ValueError as error:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        except Exception as error:
            LOGGER.exception("Simulation failed for settings %s", settings)
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": f"The simulation stopped with an error: {error}. Try other settings."},
            )
            return
        self._send_json(HTTPStatus.OK, traces)

    def _handle_research(self) -> None:
        try:
            self._send_json(HTTPStatus.OK, _load_research_bundle())
        except Exception as error:
            LOGGER.exception("Failed loading research files")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(error)})

    def _send_sse(self, event_name: str, payload: Mapping[str, Any]) -> bool:
        try:
            chunk = f"event: {event_name}\ndata: {json.dumps(payload)}\n\n".encode("utf-8")
            self.wfile.write(chunk)
            self.wfile.flush()
            return True
        except (BrokenPipeError, ConnectionResetError, OSError):
            return False

    def _handle_train_stream(self, query: Dict[str, List[str]]) -> None:
        def read(name: str, default: str) -> str:
            return query.get(name, [default])[0]

        try:
            algo = read("algo", "dqn").lower()
            if algo not in ("dqn", "q_learning"):
                raise ValueError("algo must be 'dqn' or 'q_learning'")
            default_eps = "60" if algo == "dqn" else "250"
            episodes = max(15, min(500, int(read("episodes", default_eps))))
            orders = max(15, min(150, int(read("orders", "60" if algo == "dqn" else "20"))))
            drivers = max(4, min(30, int(read("drivers", "12" if algo == "dqn" else "5"))))
            k = max(1, min(10, int(read("k", "5"))))
            fresh_penalty = float(read("fresh_penalty", "-15.0"))
            reject_prob = max(0.0, min(0.6, float(read("reject_prob", "0.1"))))
            regime = read("regime", "mixed")
            seed = int(read("seed", "1002"))
            max_trips = max(0, min(50, int(read("max_trips", "0"))))
            conditions = _parse_conditions({name: values[0] for name, values in query.items()})
        except ValueError as error:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()

        t_start = time.perf_counter()
        baseline_metrics = _run_fast_eval(
            "nearest",
            orders=orders,
            drivers=drivers,
            k=k,
            fresh_penalty=fresh_penalty,
            reject_prob=reject_prob,
            regime=regime,
            seed=seed,
            max_trips=max_trips,
            conditions=conditions,
        )

        if not self._send_sse(
            "start",
            {
                "algo": algo,
                "episodes": episodes,
                "orders": orders,
                "drivers": drivers,
                "k": k,
                "fresh_penalty": fresh_penalty,
                "reject_prob": reject_prob,
                "regime": regime,
                "seed": seed,
                "max_trips": max_trips,
                "baseline_nearest": baseline_metrics,
            },
        ):
            return

        env = FoodRescueEnv(
            n_orders=orders,
            n_drivers=drivers,
            k=k,
            fresh_penalty=fresh_penalty,
            reject_prob=reject_prob,
            regime=regime,
            seed=seed,
            max_trips_per_driver=max_trips,
            conditions=conditions,
        )

        if algo == "dqn":
            # Tune decay so epsilon reaches ~0.06 cleanly across the chosen episode budget
            decay = float(np.clip(0.06 ** (1.0 / max(10, episodes - 5)), 0.85, 0.99))
            agent: Any = DQNAgent(
                k=k,
                pair_feat_dim=env.pair_feat_dim,
                global_feat_dim=env.global_feat_dim,
                epsilon_decay=decay,
                seed=seed,
            )
            emit_every = 1
        else:
            decay = float(np.clip(0.05 ** (1.0 / max(20, episodes - 15)), 0.94, 0.996))
            agent = TabularQLearningAgent(k=k, epsilon_decay=decay, seed=seed)
            emit_every = max(1, episodes // 60)

        for ep in range(1, episodes + 1):
            ep_seed = seed + 100 + ep
            obs, _ = env.reset(seed=ep_seed)
            done = False
            ep_reward = 0.0
            while not done:
                action = agent.select_action(obs, env, explore=True)
                nobs, r, term, trunc, _ = env.step(action)
                ep_reward += r
                done = term or trunc
                if algo == "dqn":
                    agent.store(obs, action, r, nobs, done)
                    agent.train_step()
                else:
                    agent.update(obs, action, r, nobs, done)
                obs = nobs
            agent.decay_epsilon()

            if ep == 1 or ep % emit_every == 0 or ep == episodes:
                m = env.compute_metrics()
                tot_acts = max(1, sum(env.action_counts))
                defer_pct = round(100.0 * env.action_counts[k] / tot_acts, 1)
                ok = self._send_sse(
                    "progress",
                    {
                        "ep": ep,
                        "total": episodes,
                        "reward": round(ep_reward, 2),
                        "fresh_pct": m["fresh_on_time_pct"],
                        "wasted": m["food_wasted_units"],
                        "defer_pct": defer_pct,
                        "epsilon": round(float(agent.epsilon), 3),
                        "elapsed_sec": round(time.perf_counter() - t_start, 2),
                    },
                )
                if not ok:
                    return

        # Greedy evaluation on the target seed
        agent.epsilon = 0.0
        if algo == "dqn":
            agent.policy_net.eval()

        eval_obs, _ = env.reset(seed=seed)
        done = False
        eval_reward = 0.0
        while not done:
            a = agent.select_action(eval_obs, env, explore=False)
            eval_obs, r, term, trunc, _ = env.step(a)
            eval_reward += r
            done = term or trunc

        final_metrics = env.compute_metrics()
        tot_acts = max(1, sum(env.action_counts))
        final_metrics["episode_reward"] = round(eval_reward, 2)
        final_metrics["wait_pct"] = round(100.0 * env.action_counts[k] / tot_acts, 1)
        final_metrics["workload_gini"] = _compute_gini([ds.assigned_orders for ds in env.driver_states])

        meta = {
            "algo": algo,
            "label": f"Live {'DQN' if algo == 'dqn' else 'Q-Learn'} ({episodes}ep, pen={int(fresh_penalty)})",
            "episodes": episodes,
            "orders": orders,
            "drivers": drivers,
            "k": k,
            "fresh_penalty": fresh_penalty,
            "reject_prob": reject_prob,
            "regime": regime,
            "seed": seed,
            "max_trips": max_trips,
            "final_fresh_pct": final_metrics["fresh_on_time_pct"],
            "elapsed_sec": round(time.perf_counter() - t_start, 2),
        }
        with _MODEL_LOCK:
            _LIVE_TRAINED_STATE["agent"] = agent
            _LIVE_TRAINED_STATE["meta"] = meta

        self._send_sse(
            "done",
            {
                "meta": meta,
                "final_metrics": final_metrics,
                "baseline_nearest": baseline_metrics,
                "delta_fresh_pct": round(
                    final_metrics["fresh_on_time_pct"] - baseline_metrics["fresh_on_time_pct"], 2
                ),
            },
        )

    def _read_json_body(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Request body must be a JSON object.")
        return data

    def do_POST(self):
        path = urlparse(self.path).path
        if path == ROUTES_ENDPOINT:
            self._handle_routes()
            return
        if path == WHATIF_ENDPOINT:
            self._handle_whatif()
            return
        if path == BENCHMARK_ENDPOINT:
            self._handle_benchmark()
            return
        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})

    def _handle_routes(self) -> None:
        try:
            request_body = self._read_json_body()
            trips = parse_trips(request_body["trips"])
        except (KeyError, TypeError, ValueError) as error:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        try:
            routes = _ROAD_ROUTER.get_trip_routes(trips)
        except RoutingUnavailableError as error:
            self._send_json(HTTPStatus.BAD_GATEWAY, {"error": str(error)})
            return
        self._send_json(HTTPStatus.OK, {"routes": routes})

    def _handle_whatif(self) -> None:
        try:
            body = self._read_json_body()
            result = _compute_whatif(body)
        except (KeyError, TypeError, ValueError) as error:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        except Exception as error:
            LOGGER.exception("What-if inference failed")
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(error)})
            return
        self._send_json(HTTPStatus.OK, result)

    def _handle_benchmark(self) -> None:
        try:
            body = self._read_json_body()
            orders = max(10, min(500, int(body.get("orders", 100))))
            drivers = max(3, min(50, int(body.get("drivers", 20))))
            k = max(1, min(15, int(body.get("k", 5))))
            fresh_penalty = float(body.get("fresh_penalty", -15.0))
            reject_prob = max(0.0, min(0.9, float(body.get("reject_prob", 0.1))))
            regime = str(body.get("regime", "mixed"))
            seed = int(body.get("seed", 1002))
            max_trips = max(0, min(50, int(body.get("max_trips", 0))))
            with_cpsat = bool(body.get("with_cpsat", True))
            conditions = _parse_conditions(body)
        except (TypeError, ValueError) as error:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return

        t0 = time.perf_counter()
        policy_specs = [
            ("dqn", "Pair-Scoring DQN", "rl"),
            *([("dqn_original", "DQN (trained on ideal)", "rl")] if conditions is not None else []),
            ("q_learning", "Tabular Q-Learning", "rl"),
            ("dqn_no_fresh", "DQN (No Fresh Feat)", "ablation"),
            ("dqn_no_spoil", "DQN (No Spoil Pen)", "ablation"),
            ("nearest", "Nearest Driver", "heuristic"),
            ("fcfs", "First Come, First Served", "heuristic"),
            ("random", "Random Driver", "heuristic"),
        ]
        with _MODEL_LOCK:
            live_meta = _LIVE_TRAINED_STATE["meta"]
        if live_meta is not None:
            policy_specs.insert(0, ("live_trained", live_meta["label"], "live"))

        oracle: Optional[Dict[str, Any]] = None
        if with_cpsat and conditions is None and orders <= MAX_CPSAT_ORDERS:
            try:
                oracle = solve_cpsat_oracle(
                    n_orders=orders,
                    n_drivers=drivers,
                    seed=seed,
                    regime=regime,
                    fresh_penalty=fresh_penalty,
                    time_limit_sec=2.0,
                )
            except Exception as err:
                LOGGER.warning("CP-SAT failed in benchmark: %s", err)

        oracle_units = float(oracle["total_delivered_units"]) if (oracle and oracle.get("total_delivered_units")) else None

        rows: List[Dict[str, Any]] = []
        for pid, label, group in policy_specs:
            try:
                m = _run_fast_eval(
                    pid,
                    orders=orders,
                    drivers=drivers,
                    k=k,
                    fresh_penalty=fresh_penalty,
                    reject_prob=reject_prob,
                    regime=regime,
                    seed=seed,
                    max_trips=max_trips,
                    conditions=conditions,
                )
                gap = None
                if oracle_units and oracle_units > 0:
                    gap = round(max(0.0, 100.0 * (oracle_units - m["total_delivered_units"]) / oracle_units), 2)
                m["gap_to_cpsat_pct"] = gap
                rows.append({"id": pid, "label": label, "group": group, "metrics": m})
            except Exception as err:
                LOGGER.warning("Benchmark skipped %s: %s", pid, err)

        rows.sort(key=lambda r: (-r["metrics"]["fresh_on_time_pct"], r["metrics"]["food_wasted_units"]))
        self._send_json(
            HTTPStatus.OK,
            {
                "scenario": {
                    "orders": orders,
                    "drivers": drivers,
                    "k": k,
                    "fresh_penalty": fresh_penalty,
                    "reject_prob": reject_prob,
                    "regime": regime,
                    "seed": seed,
                    "max_trips": max_trips,
                },
                "oracle": oracle,
                "rows": rows,
                "total_ms": round((time.perf_counter() - t0) * 1000.0, 1),
            },
        )

    def _send_json(self, status: HTTPStatus, body: Mapping[str, object]) -> None:
        payload = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("127.0.0.1", port), DispatchHandler)
    print(f"Food Rescue Dispatch Visualizer running at http://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
