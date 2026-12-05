"""Training script for Tabular Q-Learning (20 orders) and Pair-Scoring DQN (100 & 500 orders).

Author: Zhashkeyev Aikhan
Module: DQN Architecture, Training & Evaluation Suite
"""

from __future__ import annotations

import json
import os
import time
from typing import Dict, List

import numpy as np

from agents.dqn import DQNAgent
from agents.q_learning import TabularQLearningAgent
from env.food_rescue_env import FoodRescueEnv


def train_q_learning(
    episodes: int = 400,
    n_orders: int = 20,
    n_drivers: int = 5,
    k: int = 5,
    save_path: str = "checkpoints/q_table_20.pkl",
    seed: int = 42,
) -> Dict[str, List[float]]:
    """Train Tabular Q-Learning on 20-order scenarios."""
    env = FoodRescueEnv(n_orders=n_orders, n_drivers=n_drivers, k=k, regime="mixed", seed=seed)
    agent = TabularQLearningAgent(k=k, epsilon_decay=0.99, seed=seed)
    rewards_hist: List[float] = []
    fresh_hist: List[float] = []

    t0 = time.time()
    for ep in range(episodes):
        ep_seed = seed + (ep % 60)
        obs, _ = env.reset(seed=ep_seed)
        done = False
        ep_reward = 0.0
        while not done:
            action = agent.select_action(obs, env, explore=True)
            next_obs, reward, term, trunc, _ = env.step(action)
            done = term or trunc
            agent.update(obs, action, reward, next_obs, done)
            obs = next_obs
            ep_reward += reward
        agent.decay_epsilon()
        metrics = env.compute_metrics()
        rewards_hist.append(round(ep_reward, 3))
        fresh_hist.append(metrics["fresh_on_time_pct"])

    agent.save(save_path)
    print(
        f"[Q-Learning] {episodes} eps in {time.time() - t0:.1f}s | "
        f"last-50 avg reward={np.mean(rewards_hist[-50:]):.2f}, "
        f"fresh_on_time={np.mean(fresh_hist[-50:]):.1f}% -> saved {save_path}",
        flush=True,
    )
    return {"rewards": rewards_hist, "fresh_on_time_pct": fresh_hist}


def train_dqn(
    episodes: int = 220,
    n_orders: int = 100,
    n_drivers: int = 20,
    k: int = 5,
    fresh_penalty: float = -15.0,
    include_freshness_feature: bool = True,
    regime: str = "mixed",
    save_path: str = "checkpoints/dqn_100.pt",
    seed: int = 42,
) -> Dict[str, List[float]]:
    """Train Pair-Scoring DQN on 100- or 500-order scenarios."""
    env = FoodRescueEnv(
        n_orders=n_orders,
        n_drivers=n_drivers,
        k=k,
        fresh_penalty=fresh_penalty,
        include_freshness_feature=include_freshness_feature,
        regime=regime,
        seed=seed,
    )
    agent = DQNAgent(k=k, epsilon_decay=0.982, seed=seed)
    rewards_hist: List[float] = []
    fresh_hist: List[float] = []

    t0 = time.time()
    for ep in range(episodes):
        ep_seed = seed + (ep % 80)
        obs, _ = env.reset(seed=ep_seed)
        done = False
        ep_reward = 0.0
        while not done:
            action = agent.select_action(obs, env, explore=True)
            next_obs, reward, term, trunc, _ = env.step(action)
            done = term or trunc
            agent.store(obs, action, reward, next_obs, done)
            agent.train_step()
            obs = next_obs
            ep_reward += reward
        agent.decay_epsilon()
        metrics = env.compute_metrics()
        rewards_hist.append(round(ep_reward, 3))
        fresh_hist.append(metrics["fresh_on_time_pct"])

        if (ep + 1) % 50 == 0:
            print(
                f"  [DQN n={n_orders}] ep {ep+1}/{episodes} | "
                f"avg_r={np.mean(rewards_hist[-25:]):.2f} | "
                f"fresh={np.mean(fresh_hist[-25:]):.1f}% | eps={agent.epsilon:.2f}",
                flush=True,
            )

    agent.save(save_path)
    print(
        f"[DQN n={n_orders}] Finished {episodes} eps in {time.time() - t0:.1f}s -> saved {save_path}",
        flush=True,
    )
    return {"rewards": rewards_hist, "fresh_on_time_pct": fresh_hist}


def main() -> None:
    os.makedirs("checkpoints", exist_ok=True)
    os.makedirs("results", exist_ok=True)

    curves = {}
    curves["q_learning_20"] = train_q_learning(episodes=400, save_path="checkpoints/q_table_20.pkl")
    curves["dqn_100"] = train_dqn(
        episodes=220, n_orders=100, n_drivers=20, save_path="checkpoints/dqn_100.pt"
    )
    curves["dqn_500"] = train_dqn(
        episodes=90, n_orders=500, n_drivers=50, save_path="checkpoints/dqn_500.pt"
    )
    # Ablation models on 100 orders
    curves["dqn_100_no_fresh_feat"] = train_dqn(
        episodes=180,
        n_orders=100,
        n_drivers=20,
        include_freshness_feature=False,
        save_path="checkpoints/dqn_100_no_fresh_feat.pt",
    )
    curves["dqn_100_no_spoil_pen"] = train_dqn(
        episodes=180,
        n_orders=100,
        n_drivers=20,
        fresh_penalty=0.0,
        save_path="checkpoints/dqn_100_no_spoil_pen.pt",
    )

    with open("results/training_curves.json", "w", encoding="utf-8") as f:
        json.dump(curves, f, indent=2)
    print("Saved training curves to results/training_curves.json", flush=True)


if __name__ == "__main__":
    main()
