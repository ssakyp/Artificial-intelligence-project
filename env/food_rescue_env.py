"""Gymnasium-compatible MDP simulator for dynamic rescued-food dispatch.

Author: Sultan Sakyp
Module: Environment & MDP Simulator
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import gymnasium as gym
from gymnasium import spaces
import numpy as np

from env.data_loader import Driver, Order, haversine_km, load_foodgo_scenario


@dataclass
class DriverState:
    """Mutable runtime state of a volunteer driver during an episode."""
    driver: Driver
    lat: float
    lon: float
    free_at: int
    assigned_orders: int = 0
    total_km: float = 0.0
    cooldown_until: int = 0


@dataclass
class OrderRecord:
    """Mutable runtime record of an order during an episode."""
    order: Order
    status: str = "pending"   # pending | delivered | spoiled | expired
    assigned_driver_id: Optional[int] = None
    pickup_time: Optional[int] = None
    delivery_time: Optional[int] = None
    km_driven: float = 0.0
    wait_count: int = 0
    ready_at: int = 0


class FoodRescueEnv(gym.Env):
    """Dynamic Food Rescue Dispatch MDP with fixed k+1 pair-scoring action space.

    Actions:
        0 .. k-1 : Assign current pending order to the i-th closest feasible driver.
        k        : Wait (defer current order by `wait_step` minutes).
    """

    metadata = {"render_modes": ["ansi"]}

    def __init__(
        self,
        n_orders: int = 100,
        n_drivers: int = 20,
        k: int = 5,
        fresh_penalty: float = -15.0,
        non_fresh_penalty: float = -2.0,
        km_penalty: float = -0.05,
        wait_penalty: float = -0.05,
        reject_prob: float = 0.10,
        regime: str = "mixed",
        wait_step: int = 10,
        max_waits_per_order: int = 8,
        seed: int = 42,
        include_freshness_feature: bool = True,
        max_trips_per_driver: int = 0,
        data_dir: Optional[str] = None,
    ) -> None:
        super().__init__()
        self.n_orders = n_orders
        self.n_drivers = n_drivers
        self.k = k
        self.fresh_penalty = fresh_penalty
        self.non_fresh_penalty = non_fresh_penalty
        self.km_penalty = km_penalty
        self.wait_penalty = wait_penalty
        self.reject_prob = reject_prob
        self.regime = regime
        self.wait_step = wait_step
        self.max_waits_per_order = max_waits_per_order
        self.base_seed = seed
        self.include_freshness_feature = include_freshness_feature
        self.max_trips_per_driver = max(0, int(max_trips_per_driver))
        self.data_dir = data_dir

        # Pair feature dim = 6: [norm_dist, norm_cap_ratio, norm_slack, is_fresh, norm_driver_rem_shift, is_valid]
        # Global feature dim = 6: [norm_time, is_rush, other_fresh_waiting, free_driver_ratio, current_is_fresh, norm_order_slack]
        self.pair_feat_dim = 6
        self.global_feat_dim = 6

        self.action_space = spaces.Discrete(self.k + 1)
        self.observation_space = spaces.Dict(
            {
                "pair_features": spaces.Box(
                    low=-10.0, high=10.0, shape=(self.k, self.pair_feat_dim), dtype=np.float32
                ),
                "global_features": spaces.Box(
                    low=-10.0, high=10.0, shape=(self.global_feat_dim,), dtype=np.float32
                ),
                "action_mask": spaces.Box(
                    low=0, high=1, shape=(self.k + 1,), dtype=np.int8
                ),
            }
        )

        self.orders: List[Order] = []
        self.drivers: List[Driver] = []
        self.speed_km_per_min: float = 0.5
        self.driver_states: List[DriverState] = []
        self.order_records: List[OrderRecord] = []
        self.pending_indices: List[int] = []
        self.next_arrival_ptr: int = 0
        self.current_time: int = 480
        self.rng = np.random.default_rng(seed)
        self.current_candidates: List[Tuple[int, float, int]] = []  # (driver_idx, pickup_km, total_min)
        self.has_actionable: bool = False
        self.action_counts: List[int] = [0] * (self.k + 1)

    def reset(
        self, *, seed: Optional[int] = None, options: Optional[Dict[str, Any]] = None
    ) -> Tuple[Dict[str, np.ndarray], Dict[str, Any]]:
        super().reset(seed=seed)
        ep_seed = seed if seed is not None else self.base_seed
        self.rng = np.random.default_rng(ep_seed)

        self.orders, self.drivers, self.speed_km_per_min = load_foodgo_scenario(
            n_orders=self.n_orders,
            n_drivers=self.n_drivers,
            seed=ep_seed,
            regime=self.regime,
            data_dir=self.data_dir,
        )
        self.driver_states = [
            DriverState(
                driver=d,
                lat=d.start_lat,
                lon=d.start_lon,
                free_at=d.avail_start,
            )
            for d in self.drivers
        ]
        self.order_records = [OrderRecord(order=o, ready_at=o.arrival_time) for o in self.orders]
        self.pending_indices = []
        self.next_arrival_ptr = 0
        self.current_time = self.orders[0].arrival_time if self.orders else 480
        self.has_actionable = False
        self.action_counts = [0] * (self.k + 1)
        self._advance_to_next_decision()

        obs = self._get_obs()
        info = self._get_info()
        return obs, info

    def _expire_overdue_orders(self) -> float:
        """Mark any pending orders past their latest feasible pickup time as spoiled/expired."""
        penalty = 0.0
        still_pending = []
        for idx in self.pending_indices:
            rec = self.order_records[idx]
            # If even immediate pickup cannot meet deadline, it is spoiled/expired
            if self.current_time + rec.order.trip_minutes > rec.order.deadline:
                rec.status = "spoiled" if rec.order.perishable else "expired"
                penalty += self.fresh_penalty if rec.order.perishable else self.non_fresh_penalty
            else:
                still_pending.append(idx)
        self.pending_indices = still_pending
        return penalty

    def _release_arrivals(self) -> None:
        """Add all orders with arrival_time <= current_time to pending_indices."""
        while (
            self.next_arrival_ptr < len(self.orders)
            and self.orders[self.next_arrival_ptr].arrival_time <= self.current_time
        ):
            self.pending_indices.append(self.next_arrival_ptr)
            self.next_arrival_ptr += 1

    def _advance_to_next_decision(self) -> float:
        """Advance simulation clock until an actionable order exists or the day ends."""
        penalty = 0.0
        while True:
            self._release_arrivals()
            penalty += self._expire_overdue_orders()
            actionable = [
                idx
                for idx in self.pending_indices
                if self.order_records[idx].ready_at <= self.current_time
                and len(self._get_feasible_drivers(self.order_records[idx].order)) > 0
            ]
            if actionable:
                actionable.sort(
                    key=lambda idx: (
                        self.order_records[idx].ready_at,
                        self.order_records[idx].order.arrival_time,
                        idx,
                    )
                )
                act_set = set(actionable)
                self.pending_indices = actionable + [
                    idx for idx in self.pending_indices if idx not in act_set
                ]
                self.has_actionable = True
                break

            if not self.pending_indices and self.next_arrival_ptr >= len(self.orders):
                self.has_actionable = False
                break

            next_events: List[int] = []
            if self.next_arrival_ptr < len(self.orders):
                next_events.append(self.orders[self.next_arrival_ptr].arrival_time)
            for idx in self.pending_indices:
                rec = self.order_records[idx]
                if rec.ready_at > self.current_time:
                    next_events.append(rec.ready_at)
                expire_t = rec.order.deadline - rec.order.trip_minutes + 1
                if expire_t > self.current_time:
                    next_events.append(expire_t)
            for ds in self.driver_states:
                for t_cand in (ds.free_at, ds.cooldown_until, ds.driver.avail_start):
                    if t_cand > self.current_time:
                        next_events.append(t_cand)

            next_events = [t for t in next_events if t > self.current_time]
            self.current_time = min(next_events) if next_events else (self.current_time + 5)
        return penalty

    def _get_feasible_drivers(self, order: Order) -> List[Tuple[int, float, int]]:
        """Return up to k closest feasible drivers as (driver_idx, pickup_km, total_minutes)."""
        candidates: List[Tuple[int, float, int]] = []
        for d_idx, ds in enumerate(self.driver_states):
            d = ds.driver
            if self.max_trips_per_driver > 0 and ds.assigned_orders >= self.max_trips_per_driver:
                continue
            if d.capacity < order.quantity:
                continue
            if ds.free_at > self.current_time or ds.cooldown_until > self.current_time:
                continue
            if self.current_time < d.avail_start or self.current_time > d.avail_end:
                continue
            pickup_km = haversine_km(ds.lat, ds.lon, order.p_lat, order.p_lon)
            pickup_min = max(1, int(math.ceil(pickup_km / self.speed_km_per_min)))
            total_min = pickup_min + order.trip_minutes
            if self.current_time + total_min > min(order.deadline, d.avail_end):
                continue
            candidates.append((d_idx, pickup_km, total_min))

        candidates.sort(key=lambda x: x[1])
        return candidates[: self.k]

    def _get_obs(self) -> Dict[str, np.ndarray]:
        pair_feats = np.zeros((self.k, self.pair_feat_dim), dtype=np.float32)
        mask = np.zeros(self.k + 1, dtype=np.int8)
        mask[self.k] = 1  # Wait action is always valid

        if not self.pending_indices or not self.has_actionable:
            self.current_candidates = []
            global_feats = np.zeros(self.global_feat_dim, dtype=np.float32)
            return {
                "pair_features": pair_feats,
                "global_features": global_feats,
                "action_mask": mask,
            }

        curr_idx = self.pending_indices[0]
        rec = self.order_records[curr_idx]
        order = rec.order
        self.current_candidates = self._get_feasible_drivers(order)

        for slot, (d_idx, pickup_km, total_min) in enumerate(self.current_candidates):
            ds = self.driver_states[d_idx]
            slack = max(0, order.deadline - (self.current_time + total_min))
            rem_shift = max(0, ds.driver.avail_end - self.current_time)
            fresh_val = 1.0 if (order.perishable and self.include_freshness_feature) else 0.0
            pair_feats[slot] = np.array(
                [
                    min(pickup_km / 20.0, 2.0),
                    (ds.driver.capacity - order.quantity) / 5.0,
                    min(slack / 60.0, 3.0),
                    fresh_val,
                    min(rem_shift / 240.0, 2.0),
                    1.0,
                ],
                dtype=np.float32,
            )
            mask[slot] = 1

        if rec.wait_count >= self.max_waits_per_order and len(self.current_candidates) > 0:
            mask[self.k] = 0

        free_drivers = sum(
            1
            for ds in self.driver_states
            if ds.free_at <= self.current_time
            and ds.cooldown_until <= self.current_time
            and ds.driver.avail_start <= self.current_time <= ds.driver.avail_end
        )
        rush_flag = 1.0 if (645 <= self.current_time <= 735 or 840 <= self.current_time <= 930) else 0.0
        other_fresh = any(self.order_records[j].order.perishable for j in self.pending_indices[1:])
        other_fresh_flag = 1.0 if (self.include_freshness_feature and other_fresh) else 0.0
        fresh_global = 1.0 if (order.perishable and self.include_freshness_feature) else 0.0
        order_slack = min(max(0, order.deadline - (self.current_time + order.trip_minutes)) / 120.0, 2.0)

        global_feats = np.array(
            [
                (self.current_time - 480.0) / 540.0,
                rush_flag,
                other_fresh_flag,
                free_drivers / max(1, len(self.driver_states)),
                fresh_global,
                order_slack,
            ],
            dtype=np.float32,
        )

        return {
            "pair_features": pair_feats,
            "global_features": global_feats,
            "action_mask": mask,
        }

    def step(self, action: int) -> Tuple[Dict[str, np.ndarray], float, bool, bool, Dict[str, Any]]:
        if not self.pending_indices or not self.has_actionable:
            return self._get_obs(), 0.0, True, False, self._get_info()

        rec = self.order_records[self.pending_indices[0]]
        order = rec.order
        reward = 0.0

        # If invalid driver slot chosen, fallback to wait
        if action < 0 or action >= self.k or action >= len(self.current_candidates):
            action = self.k

        if action == self.k and rec.wait_count >= self.max_waits_per_order and len(self.current_candidates) > 0:
            action = 0

        self.action_counts[action] += 1

        if action == self.k:
            # Non-blocking defer: move ready_at forward so waiting fresh orders can take priority
            rec.wait_count += 1
            rec.ready_at = self.current_time + self.wait_step
            reward += self.wait_penalty
        else:
            d_idx, pickup_km, total_min = self.current_candidates[action]
            ds = self.driver_states[d_idx]

            # Synthetic driver rejection check
            if self.rng.random() < self.reject_prob:
                ds.cooldown_until = self.current_time + 5
                reward += self.wait_penalty
            else:
                # Successful assignment
                self.pending_indices.pop(0)
                total_km = pickup_km + order.trip_km
                delivery_time = self.current_time + total_min
                pickup_min = max(1, int(math.ceil(pickup_km / self.speed_km_per_min)))

                rec.status = "delivered"
                rec.assigned_driver_id = ds.driver.driver_id
                rec.pickup_time = self.current_time + pickup_min
                rec.delivery_time = delivery_time
                rec.km_driven = total_km

                ds.lat = order.d_lat
                ds.lon = order.d_lon
                ds.free_at = delivery_time
                ds.assigned_orders += 1
                ds.total_km += total_km

                fresh_bonus = (2.0 * float(order.quantity)) if (order.perishable and self.fresh_penalty < 0) else 0.0
                reward += float(order.quantity) + fresh_bonus + self.km_penalty * total_km

        reward += self._advance_to_next_decision()
        terminated = len(self.pending_indices) == 0 and self.next_arrival_ptr >= len(self.orders)
        obs = self._get_obs()
        info = self._get_info()
        return obs, float(reward), terminated, False, info

    def _get_info(self) -> Dict[str, Any]:
        return {"current_time": self.current_time, "pending": len(self.pending_indices)}

    def compute_metrics(self) -> Dict[str, float]:
        """Compute the 5 proposal evaluation metrics at episode end."""
        fresh_orders = [r for r in self.order_records if r.order.perishable]
        fresh_on_time = sum(
            1
            for r in fresh_orders
            if r.status == "delivered" and r.delivery_time is not None and r.delivery_time <= r.order.deadline
        )
        fresh_on_time_pct = (
            100.0 * fresh_on_time / len(fresh_orders) if fresh_orders else 100.0
        )

        delivered_orders = [r for r in self.order_records if r.status == "delivered"]
        total_delivered_units = sum(r.order.quantity for r in delivered_orders)
        wasted_units = sum(
            r.order.quantity for r in self.order_records if r.status != "delivered"
        )

        if delivered_orders:
            avg_delivery_min = float(
                np.mean(
                    [r.delivery_time - r.order.arrival_time for r in delivered_orders if r.delivery_time is not None]
                )
            )
            total_km = sum(r.km_driven for r in delivered_orders)
            km_per_unit = total_km / max(1, total_delivered_units)
        else:
            avg_delivery_min = 0.0
            km_per_unit = 0.0

        overall_on_time_pct = 100.0 * len(delivered_orders) / max(1, len(self.order_records))
        return {
            "fresh_on_time_pct": round(fresh_on_time_pct, 2),
            "food_wasted_units": float(wasted_units),
            "avg_delivery_time_min": round(avg_delivery_min, 2),
            "km_per_unit": round(km_per_unit, 2),
            "overall_delivered_pct": round(overall_on_time_pct, 2),
            "total_delivered_units": float(total_delivered_units),
        }
