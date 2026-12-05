"""Tabular Q-Learning agent with state discretization for 20-order dispatch.

Author: Nurkin Aidar
Module: Baselines & Tabular Q-Learning
"""

from __future__ import annotations

import os
import pickle
from collections import defaultdict
from typing import Dict, Tuple

import numpy as np

from env.food_rescue_env import FoodRescueEnv


class TabularQLearningAgent:
    """Discrete-state Q-learning agent supporting masked k+1 actions."""

    name = "q_learning"

    def __init__(
        self,
        k: int = 5,
        alpha: float = 0.15,
        gamma: float = 0.95,
        epsilon: float = 1.0,
        epsilon_min: float = 0.05,
        epsilon_decay: float = 0.992,
        seed: int = 42,
    ) -> None:
        self.k = k
        self.alpha = alpha
        self.gamma = gamma
        self.epsilon = epsilon
        self.epsilon_min = epsilon_min
        self.epsilon_decay = epsilon_decay
        self.rng = np.random.default_rng(seed)
        self.q_table: Dict[Tuple[int, ...], np.ndarray] = defaultdict(
            lambda: np.zeros(self.k + 1, dtype=np.float64)
        )

    @staticmethod
    def discretize_state(obs: Dict[str, np.ndarray], k: int) -> Tuple[int, ...]:
        """Map continuous pair + global features into a compact discrete state tuple."""
        mask = obs["action_mask"]
        pair = obs["pair_features"]
        glob = obs["global_features"]

        n_feasible = int(np.sum(mask[:k]))
        if n_feasible > 0:
            dist_km = pair[0, 0] * 20.0
            dist_bin = 0 if dist_km < 4.0 else (1 if dist_km < 10.0 else 2)
            slack_min = pair[0, 2] * 60.0
            slack_bin = 0 if slack_min < 15.0 else (1 if slack_min < 40.0 else 2)
        else:
            dist_bin = 3
            slack_bin = 3

        is_fresh = int(glob[3] > 0.5)
        queue_len = glob[1] * 10.0
        queue_bin = 0 if queue_len <= 1.5 else (1 if queue_len <= 3.5 else 2)
        free_ratio = glob[2]
        free_bin = 0 if free_ratio < 0.25 else (1 if free_ratio < 0.6 else 2)

        return (n_feasible, dist_bin, slack_bin, is_fresh, queue_bin, free_bin)

    def select_action(
        self, obs: Dict[str, np.ndarray], env: FoodRescueEnv | None = None, explore: bool = False
    ) -> int:
        mask = obs["action_mask"]
        valid_actions = [a for a in range(self.k + 1) if mask[a] == 1]
        if not valid_actions:
            return self.k

        if explore and self.rng.random() < self.epsilon:
            return int(self.rng.choice(valid_actions))

        state = self.discretize_state(obs, self.k)
        q_vals = self.q_table[state]
        masked_q = np.full(self.k + 1, -1e9, dtype=np.float64)
        for a in valid_actions:
            masked_q[a] = q_vals[a]
        return int(np.argmax(masked_q))

    def update(
        self,
        obs: Dict[str, np.ndarray],
        action: int,
        reward: float,
        next_obs: Dict[str, np.ndarray],
        done: bool,
    ) -> None:
        state = self.discretize_state(obs, self.k)
        if done:
            target = reward
        else:
            next_state = self.discretize_state(next_obs, self.k)
            next_mask = next_obs["action_mask"]
            valid_next = [a for a in range(self.k + 1) if next_mask[a] == 1]
            max_next_q = max(self.q_table[next_state][a] for a in valid_next) if valid_next else 0.0
            target = reward + self.gamma * max_next_q

        td_error = target - self.q_table[state][action]
        self.q_table[state][action] += self.alpha * td_error

    def decay_epsilon(self) -> None:
        self.epsilon = max(self.epsilon_min, self.epsilon * self.epsilon_decay)

    def save(self, path: str) -> None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        payload = {"k": self.k, "q_table": dict(self.q_table)}
        with open(path, "wb") as f:
            pickle.dump(payload, f)

    @classmethod
    def load(cls, path: str) -> "TabularQLearningAgent":
        with open(path, "rb") as f:
            payload = pickle.load(f)
        agent = cls(k=payload["k"], epsilon=0.0)
        for state, vals in payload["q_table"].items():
            agent.q_table[state] = vals
        return agent
