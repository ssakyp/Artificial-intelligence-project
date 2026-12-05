"""Heuristic dispatch baselines: Random, FCFS, and Nearest Driver.

Author: Nurkin Aidar
Module: Baselines & Tabular Q-Learning
"""

from __future__ import annotations

from typing import Dict
import numpy as np

from env.food_rescue_env import FoodRescueEnv


class BasePolicy:
    """Common interface for dispatch policies."""

    name: str = "base"

    def select_action(self, obs: Dict[str, np.ndarray], env: FoodRescueEnv) -> int:
        raise NotImplementedError


class RandomPolicy(BasePolicy):
    """Assigns each order to a uniformly random feasible driver (or waits if none)."""

    name = "random"

    def __init__(self, seed: int = 42) -> None:
        self.rng = np.random.default_rng(seed)

    def select_action(self, obs: Dict[str, np.ndarray], env: FoodRescueEnv) -> int:
        mask = obs["action_mask"]
        valid_drivers = [i for i in range(env.k) if mask[i] == 1]
        if not valid_drivers:
            return env.k
        return int(self.rng.choice(valid_drivers))


class FCFSPolicy(BasePolicy):
    """First-Come-First-Served: assigns to the feasible driver who became free earliest."""

    name = "fcfs"

    def select_action(self, obs: Dict[str, np.ndarray], env: FoodRescueEnv) -> int:
        if not env.current_candidates:
            return env.k
        best_slot = 0
        best_key = (float("inf"), float("inf"))
        for slot, (d_idx, _, _) in enumerate(env.current_candidates):
            ds = env.driver_states[d_idx]
            key = (ds.free_at, ds.driver.driver_id)
            if key < best_key:
                best_key = key
                best_slot = slot
        return best_slot


class NearestDriverPolicy(BasePolicy):
    """Greedy myopic baseline: always picks the closest feasible driver (slot 0)."""

    name = "nearest"

    def select_action(self, obs: Dict[str, np.ndarray], env: FoodRescueEnv) -> int:
        mask = obs["action_mask"]
        if mask[0] == 1:
            return 0
        return env.k


def get_baseline_policy(name: str, seed: int = 42) -> BasePolicy:
    """Factory for baseline heuristic policies."""
    key = name.lower()
    if key == "random":
        return RandomPolicy(seed=seed)
    if key == "fcfs":
        return FCFSPolicy()
    if key in ("nearest", "nearest_driver"):
        return NearestDriverPolicy()
    raise ValueError(f"Unknown baseline policy: {name}")
