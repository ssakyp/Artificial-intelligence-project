"""Lightweight local web server for interactive Food Rescue Dispatch visualization.

Run:
    .venv/bin/python frontend/server.py
Then open http://127.0.0.1:8080 in your browser.
"""

from __future__ import annotations

import json
import logging
import os
import re
import sys
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Mapping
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
from frontend.map_tiles import TileCache, TileCoordinate, TileUnavailableError
from frontend.road_routes import RoadRouter, RoutingUnavailableError, parse_trips


_MODEL_CACHE: Dict[str, Any] = {}
LOGGER = logging.getLogger(__name__)
SIMULATE_ENDPOINT = "/api/simulate"
BASELINE_POLICY = "nearest"
ROUTES_ENDPOINT = "/api/routes"
ROUTE_CACHE_PATH = Path(ROOT_DIR) / ".cache" / "road_routes.json"
_ROAD_ROUTER = RoadRouter(ROUTE_CACHE_PATH)
TILES_PATH_PATTERN = re.compile(r"^/tiles/(\d+)/(\d+)/(\d+)\.png$")
TILE_CACHE_DIR = Path(ROOT_DIR) / ".cache" / "tiles"
TILE_MAX_AGE_SECONDS = 7 * 24 * 60 * 60
_TILE_CACHE = TileCache(TILE_CACHE_DIR)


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

    # Track per-driver trips, deferrals, and decision events for smooth animation
    trips: List[Dict[str, Any]] = []
    decision_events: List[Dict[str, Any]] = []
    wait_intervals: List[Dict[str, Any]] = []
    prev_assigned = {ds.driver.driver_id: 0 for ds in env.driver_states}
    prev_locs = {ds.driver.driver_id: (ds.lat, ds.lon) for ds in env.driver_states}

    done = False
    while not done:
        t_now = env.current_time
        curr_rec = (
            env.order_records[env.pending_indices[0]]
            if (env.has_actionable and env.pending_indices)
            else None
        )
        cand_driver_id = None
        if curr_rec is not None:
            pass
        action = policy.select_action(obs, env)
        if curr_rec is not None and 0 <= action < len(env.current_candidates):
            cand_idx = env.current_candidates[action][0]
            cand_driver_id = env.driver_states[cand_idx].driver.driver_id

        obs, _, term, trunc, _ = env.step(action)
        done = term or trunc

        dispatched_order = None
        for ds in env.driver_states:
            did = ds.driver.driver_id
            if ds.assigned_orders > prev_assigned[did]:
                for rec in env.order_records:
                    if (
                        rec.status == "delivered"
                        and rec.assigned_driver_id == did
                        and rec.pickup_time is not None
                        and rec.pickup_time >= t_now
                    ):
                        if not any(tr["order_id"] == rec.order.order_id for tr in trips):
                            start_lat, start_lon = prev_locs[did]
                            trips.append(
                                {
                                    "driver_id": did,
                                    "order_id": rec.order.order_id,
                                    "fresh": rec.order.perishable,
                                    "qty": rec.order.quantity,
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
                            dispatched_order = rec.order.order_id
                            break
                prev_assigned[did] = ds.assigned_orders
                prev_locs[did] = (ds.lat, ds.lon)

        if curr_rec is not None:
            if action == env.k:
                wait_intervals.append(
                    {
                        "order_id": curr_rec.order.order_id,
                        "start": t_now,
                        "end": t_now + env.wait_step,
                    }
                )
                decision_events.append(
                    {
                        "time": t_now,
                        "order_id": curr_rec.order.order_id,
                        "fresh": curr_rec.order.perishable,
                        "qty": curr_rec.order.quantity,
                        "action_type": "defer",
                        "driver_id": None,
                    }
                )
            elif dispatched_order is not None:
                decision_events.append(
                    {
                        "time": t_now,
                        "order_id": curr_rec.order.order_id,
                        "fresh": curr_rec.order.perishable,
                        "qty": curr_rec.order.quantity,
                        "action_type": "nearest" if action == 0 else "alt_driver",
                        "driver_id": cand_driver_id,
                    }
                )
            else:
                decision_events.append(
                    {
                        "time": t_now,
                        "order_id": curr_rec.order.order_id,
                        "fresh": curr_rec.order.perishable,
                        "qty": curr_rec.order.quantity,
                        "action_type": "rejected",
                        "driver_id": cand_driver_id,
                    }
                )

    order_outcomes = {
        rec.order.order_id: {
            "status": rec.status,
            "delivery_time": rec.delivery_time,
            "driver_id": rec.assigned_driver_id,
            "deadline": rec.order.deadline,
            "expire_time": rec.order.deadline - rec.order.trip_minutes + 1,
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
        "wait_intervals": wait_intervals,
        "decision_events": decision_events,
    }


def _parse_simulation_settings(query: Dict[str, List[str]]) -> Dict[str, Any]:
    def read(name: str, default: str) -> str:
        return query.get(name, [default])[0]

    return {
        "policy_name": read("policy", "dqn"),
        "orders": int(read("orders", "100")),
        "drivers": int(read("drivers", "20")),
        "k": int(read("k", "5")),
        "fresh_penalty": float(read("fresh_penalty", "-15.0")),
        "reject_prob": float(read("reject_prob", "0.1")),
        "regime": read("regime", "mixed"),
        "seed": int(read("seed", "42")),
    }


class DispatchHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=os.path.dirname(__file__), **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == SIMULATE_ENDPOINT:
            self._handle_simulate(parse_qs(parsed.query))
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
        try:
            traces = {
                "selected": _simulate_trace(**settings),
                "baseline": _simulate_trace(**{**settings, "policy_name": BASELINE_POLICY}),
            }
        except Exception as error:
            LOGGER.exception("Simulation failed for settings %s", settings)
            self._send_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                {"error": f"The simulation stopped with an error: {error}. Try other settings."},
            )
            return
        self._send_json(HTTPStatus.OK, traces)

    def do_POST(self):
        if urlparse(self.path).path != ROUTES_ENDPOINT:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown endpoint"})
            return
        try:
            request_body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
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
