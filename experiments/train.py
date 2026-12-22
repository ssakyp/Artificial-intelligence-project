"""Training script for Tabular Q-Learning (20 orders) and Pair-Scoring DQN (100 & 500 orders).

Author: Zhashkeyev Aikhan
Module: DQN Architecture, Training & Evaluation Suite
"""

from __future__ import annotations

import copy
import json
import os
import time
from typing import Dict, List, Optional

import numpy as np

from agents.dqn import DQNAgent
from agents.q_learning import TabularQLearningAgent
from env.conditions import ConditionSettings
from env.food_rescue_env import FoodRescueEnv


VAL_SEEDS = list(range(900, 910))


def _validate_agent(
    agent,
    seeds: List[int],
    n_orders: int,
    n_drivers: int,
    k: int,
    fresh_penalty: float,
    include_freshness_feature: bool,
    regime: str,
    conditions: Optional[ConditionSettings] = None,
) -> tuple[float, float, float]:
    """Evaluate greedy policy on held-out validation seeds."""
    env = FoodRescueEnv(
        n_orders=n_orders,
        n_drivers=n_drivers,
        k=k,
        fresh_penalty=fresh_penalty,
        include_freshness_feature=include_freshness_feature,
        regime=regime,
        seed=seeds[0],
        conditions=conditions,
    )
    rewards, fresh_pcts, wasted = [], [], []
    for s in seeds:
        obs, _ = env.reset(seed=s)
        done = False
        ep_r = 0.0
        while not done:
            action = agent.select_action(obs, env, explore=False)
            obs, r, term, trunc, _ = env.step(action)
            ep_r += r
            done = term or trunc
        m = env.compute_metrics()
        rewards.append(ep_r)
        fresh_pcts.append(m["fresh_on_time_pct"])
        wasted.append(m["food_wasted_units"])
    return float(np.mean(rewards)), float(np.mean(fresh_pcts)), float(np.mean(wasted))


def train_q_learning(
    episodes: int = 800,
    n_orders: int = 20,
    n_drivers: int = 5,
    k: int = 5,
    save_path: str = "checkpoints/q_table_20.pkl",
    seed: int = 42,
) -> Dict[str, List[float]]:
    """Train Tabular Q-Learning on 20-order scenarios with validation selection."""
    env = FoodRescueEnv(n_orders=n_orders, n_drivers=n_drivers, k=k, regime="mixed", seed=seed)
    agent = TabularQLearningAgent(k=k, epsilon_decay=0.994, seed=seed)
    rewards_hist: List[float] = []
    fresh_hist: List[float] = []

    best_score = -1e18
    best_q_table = None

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
            agent.update(obs, action, reward, next_obs, done)
            obs = next_obs
            ep_reward += reward
        agent.decay_epsilon()
        metrics = env.compute_metrics()
        rewards_hist.append(round(ep_reward, 3))
        fresh_hist.append(metrics["fresh_on_time_pct"])

        if ep >= 299 and (ep + 1) % 100 == 0:
            val_r, val_f, val_w = _validate_agent(
                agent, VAL_SEEDS, n_orders, n_drivers, k, -15.0, True, "mixed"
            )
            if val_r > best_score:
                best_score = val_r
                best_q_table = copy.deepcopy(dict(agent.q_table))
            print(
                f"  [Q-Learning] ep {ep+1}/{episodes} | val_r={val_r:.2f} | "
                f"val_fresh={val_f:.1f}% | val_waste={val_w:.1f}",
                flush=True,
            )

    if best_q_table is not None:
        agent.q_table.clear()
        agent.q_table.update(best_q_table)
    agent.save(save_path)
    print(
        f"[Q-Learning] {episodes} eps in {time.time() - t0:.1f}s | "
        f"best_val_r={best_score:.2f} -> saved {save_path}",
        flush=True,
    )
    return {"rewards": rewards_hist, "fresh_on_time_pct": fresh_hist}


def train_dqn(
    episodes: int = 240,
    n_orders: int = 100,
    n_drivers: int = 20,
    k: int = 5,
    fresh_penalty: float = -15.0,
    include_freshness_feature: bool = True,
    regime: str = "mixed",
    save_path: str = "checkpoints/dqn_100.pt",
    warm_start_path: Optional[str] = None,
    seed: int = 42,
    conditions: Optional[ConditionSettings] = None,
    learning_rate: float = 1.5e-3,
    gamma: float = 0.96,
    training_days: int = 80,
    validation_seeds: Optional[List[int]] = None,
    include_condition_features: bool = True,
) -> Dict[str, List[float]]:
    """Train Pair-Scoring DQN on 100- or 500-order scenarios with validation selection."""
    env = FoodRescueEnv(
        n_orders=n_orders,
        n_drivers=n_drivers,
        k=k,
        fresh_penalty=fresh_penalty,
        include_freshness_feature=include_freshness_feature,
        regime=regime,
        seed=seed,
        conditions=conditions,
        include_condition_features=include_condition_features,
    )
    init_eps = 0.25 if warm_start_path else 1.0
    eps_decay = 0.96 if warm_start_path else 0.98
    agent = DQNAgent(
        k=k,
        pair_feat_dim=env.pair_feat_dim,
        global_feat_dim=env.global_feat_dim,
        epsilon=init_eps,
        epsilon_decay=eps_decay,
        lr=learning_rate,
        gamma=gamma,
        seed=seed,
    )
    if warm_start_path:
        agent.load_weights_from(warm_start_path)

    rewards_hist: List[float] = []
    fresh_hist: List[float] = []
    val_seeds = validation_seeds or (VAL_SEEDS[:5] if n_orders >= 300 else VAL_SEEDS)
    val_start = 19 if warm_start_path else 89
    val_every = 20 if warm_start_path else 30

    best_score = -1e18
    best_state = copy.deepcopy(agent.policy_net.state_dict())

    t0 = time.time()
    for ep in range(episodes):
        ep_seed = seed + (ep % training_days)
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

        if ep >= val_start and (ep + 1) % val_every == 0:
            val_r, val_f, val_w = _validate_agent(
                agent, val_seeds, n_orders, n_drivers, k, fresh_penalty, include_freshness_feature, regime, conditions
            )
            if val_r > best_score:
                best_score = val_r
                best_state = copy.deepcopy(agent.policy_net.state_dict())
            print(
                f"  [DQN n={n_orders}] ep {ep+1}/{episodes} | val_r={val_r:.2f} | "
                f"val_fresh={val_f:.1f}% | val_waste={val_w:.1f} | eps={agent.epsilon:.2f}",
                flush=True,
            )

    agent.policy_net.load_state_dict(best_state)
    agent.target_net.load_state_dict(best_state)
    agent.save(save_path)
    print(
        f"[DQN n={n_orders}] Finished {episodes} eps in {time.time() - t0:.1f}s | "
        f"best_val_r={best_score:.2f} -> saved {save_path}",
        flush=True,
    )
    return {"rewards": rewards_hist, "fresh_on_time_pct": fresh_hist}


def main() -> None:
    os.makedirs("checkpoints", exist_ok=True)
    os.makedirs("results", exist_ok=True)

    curves = {}
    curves["q_learning_20"] = train_q_learning(episodes=800, save_path="checkpoints/q_table_20.pkl")
    curves["dqn_100"] = train_dqn(
        episodes=240, n_orders=100, n_drivers=20, save_path="checkpoints/dqn_100.pt"
    )
    curves["dqn_500"] = train_dqn(
        episodes=80,
        n_orders=500,
        n_drivers=50,
        warm_start_path="checkpoints/dqn_100.pt",
        save_path="checkpoints/dqn_500.pt",
    )
    # Ablation models on 100 orders
    curves["dqn_100_no_fresh_feat"] = train_dqn(
        episodes=200,
        n_orders=100,
        n_drivers=20,
        include_freshness_feature=False,
        save_path="checkpoints/dqn_100_no_fresh_feat.pt",
    )
    curves["dqn_100_no_spoil_pen"] = train_dqn(
        episodes=200,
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
