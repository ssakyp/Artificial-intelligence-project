"""Lightweight local web server for interactive Food Rescue Dispatch visualization.

Run:
    .venv/bin/python frontend/server.py
Then open http://127.0.0.1:8080 in your browser.
"""

from __future__ import annotations

import json
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List
from urllib.parse import parse_qs, urlparse

# Ensure project root is on sys.path
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from agents.dqn import DQNAgent
from agents.q_learning import TabularQLearningAgent
from baselines.heuristics import get_baseline_policy
from env.data_loader import resource_path
from env.food_rescue_env import FoodRescueEnv


_MODEL_CACHE: Dict[str, Any] = {}


def _get_policy(name: str, seed: int):
    if name == "dqn":
        return lambda orders: _load_dqn(orders)
    if name == "q_learning":
        return _load_q_table()
    return get_baseline_policy(name, seed=seed)


def _load_dqn(orders: int) -> DQNAgent:
    ckpt_name = "dqn_500.pt" if orders >= 300 else "dqn_100.pt"
    if ckpt_name not in _MODEL_CACHE:
        _MODEL_CACHE[ckpt_name] = DQNAgent.load(resource_path(os.path.join("checkpoints", ckpt_name)))
    return _MODEL_CACHE[ckpt_name]


def _load_q_table() -> TabularQLearningAgent:
    if "q_table" not in _MODEL_CACHE:
        _MODEL_CACHE["q_table"] = TabularQLearningAgent.load(
            resource_path(os.path.join("checkpoints", "q_table_20.pkl"))
        )
    return _MODEL_CACHE["q_table"]


def _simulate_trace(
    policy_name: str,
    orders: int,
    drivers: int,
    k: int,
    fresh_penalty: float,
    reject_prob: float,
    regime: str,
    seed: int,
) -> Dict[str, Any]:
    env = FoodRescueEnv(
        n_orders=orders,
        n_drivers=drivers,
        k=k,
        fresh_penalty=fresh_penalty,
        reject_prob=reject_prob,
        regime=regime,
        seed=seed,
    )
    obs, _ = env.reset(seed=seed)

    if policy_name == "dqn":
        policy = _load_dqn(orders)
    elif policy_name == "q_learning":
        policy = _load_q_table()
    else:
        policy = get_baseline_policy(policy_name, seed=seed)

    # Record initial static metadata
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
        }
        for d in env.drivers
    ]

    # Track per-driver trips for smooth animation
    trips: List[Dict[str, Any]] = []
    prev_assigned = {ds.driver.driver_id: 0 for ds in env.driver_states}
    prev_locs = {ds.driver.driver_id: (ds.lat, ds.lon) for ds in env.driver_states}

    done = False
    while not done:
        t_now = env.current_time
        action = policy.select_action(obs, env)
        obs, _, term, trunc, _ = env.step(action)
        done = term or trunc

        for ds in env.driver_states:
            did = ds.driver.driver_id
            if ds.assigned_orders > prev_assigned[did]:
                # Find the newly delivered order for this driver
                for rec in env.order_records:
                    if (
                        rec.status == "delivered"
                        and rec.assigned_driver_id == did
                        and rec.pickup_time is not None
                        and rec.pickup_time >= t_now
                    ):
                        # Avoid duplicate trip entries
                        if not any(tr["order_id"] == rec.order.order_id for tr in trips):
                            start_lat, start_lon = prev_locs[did]
                            trips.append(
                                {
                                    "driver_id": did,
                                    "order_id": rec.order.order_id,
                                    "fresh": rec.order.perishable,
                                    "start_time": t_now,
                                    "pickup_time": rec.pickup_time,
                                    "end_time": rec.delivery_time,
                                    "s_lat": start_lat,
                                    "s_lon": start_lon,
                                    "p_lat": rec.order.p_lat,
                                    "p_lon": rec.order.p_lon,
                                    "d_lat": rec.order.d_lat,
                                    "d_lon": rec.order.d_lon,
                                }
                            )
                            break
                prev_assigned[did] = ds.assigned_orders
                prev_locs[did] = (ds.lat, ds.lon)

    order_outcomes = {
        rec.order.order_id: {
            "status": rec.status,
            "delivery_time": rec.delivery_time,
            "driver_id": rec.assigned_driver_id,
        }
        for rec in env.order_records
    }

    return {
        "policy": policy_name,
        "metrics": env.compute_metrics(),
        "orders": orders_meta,
        "drivers": drivers_meta,
        "trips": trips,
        "outcomes": order_outcomes,
    }


class DispatchHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(__file__), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/api/simulate":
            qs = parse_qs(parsed.query)
            policy = qs.get("policy", ["dqn"])[0]
            orders = int(qs.get("orders", ["100"])[0])
            drivers = int(qs.get("drivers", ["20"])[0])
            k = int(qs.get("k", ["5"])[0])
            fresh_penalty = float(qs.get("fresh_penalty", ["-15.0"])[0])
            reject_prob = float(qs.get("reject_prob", ["0.1"])[0])
            regime = qs.get("regime", ["mixed"])[0]
            seed = int(qs.get("seed", ["42"])[0])

            selected_trace = _simulate_trace(
                policy, orders, drivers, k, fresh_penalty, reject_prob, regime, seed
            )
            baseline_trace = _simulate_trace(
                "nearest", orders, drivers, k, fresh_penalty, reject_prob, regime, seed
            )
            payload = json.dumps({"selected": selected_trace, "baseline": baseline_trace}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        super().do_GET()


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("127.0.0.1", port), DispatchHandler)
    print(f"Food Rescue Dispatch Visualizer running at http://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
