"""Parameterized CLI entrypoint for live code defense and PyInstaller packaging.

Usage example:
    python run_demo.py --policy dqn --orders 100 --drivers 20 --k 5 \
        --fresh-penalty -15.0 --reject-prob 0.1 --seed 42
"""

from __future__ import annotations

import argparse
import json
import os
import time
from typing import Dict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from agents.dqn import DQNAgent
from agents.q_learning import TabularQLearningAgent
from baselines.heuristics import get_baseline_policy
from env.cpsat_oracle import solve_cpsat_oracle
from env.data_loader import resource_path
from env.food_rescue_env import FoodRescueEnv


def _run_episode(
    policy,
    orders: int,
    drivers: int,
    k: int,
    fresh_penalty: float,
    reject_prob: float,
    regime: str,
    seed: int,
) -> tuple[Dict[str, float], float]:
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
    done = False
    total_reward = 0.0
    while not done:
        action = policy.select_action(obs, env)
        obs, r, term, trunc, _ = env.step(action)
        total_reward += r
        done = term or trunc
    metrics = env.compute_metrics()
    metrics["episode_reward"] = round(total_reward, 2)
    return metrics, total_reward


def _load_or_train_rl(args: argparse.Namespace):
    if args.policy == "q_learning":
        ckpt = resource_path(os.path.join("checkpoints", "q_table_20.pkl"))
        if args.train_episodes > 0 or not os.path.exists(ckpt):
            print(f"[Live Training] Tabular Q-Learning for {max(20, args.train_episodes)} episodes...")
            agent = TabularQLearningAgent(k=args.k, seed=args.seed)
            env = FoodRescueEnv(
                n_orders=args.orders,
                n_drivers=args.drivers,
                k=args.k,
                fresh_penalty=args.fresh_penalty,
                reject_prob=args.reject_prob,
                regime=args.regime,
                seed=args.seed,
            )
            for ep in range(max(20, args.train_episodes)):
                obs, _ = env.reset(seed=args.seed + ep)
                done = False
                while not done:
                    a = agent.select_action(obs, env, explore=True)
                    nobs, r, term, trunc, _ = env.step(a)
                    done = term or trunc
                    agent.update(obs, a, r, nobs, done)
                    obs = nobs
                agent.decay_epsilon()
            agent.epsilon = 0.0
            return agent
        return TabularQLearningAgent.load(ckpt)

    if args.policy == "dqn":
        ckpt_name = "dqn_500.pt" if args.orders >= 300 else "dqn_100.pt"
        ckpt = resource_path(os.path.join("checkpoints", ckpt_name))
        if args.train_episodes > 0 or not os.path.exists(ckpt):
            n_eps = max(10, args.train_episodes)
            print(f"[Live Training] Pair-Scoring DQN for {n_eps} episodes...")
            agent = DQNAgent(k=args.k, seed=args.seed)
            env = FoodRescueEnv(
                n_orders=args.orders,
                n_drivers=args.drivers,
                k=args.k,
                fresh_penalty=args.fresh_penalty,
                reject_prob=args.reject_prob,
                regime=args.regime,
                seed=args.seed,
            )
            for ep in range(n_eps):
                obs, _ = env.reset(seed=args.seed + ep)
                done = False
                while not done:
                    a = agent.select_action(obs, env, explore=True)
                    nobs, r, term, trunc, _ = env.step(a)
                    done = term or trunc
                    agent.store(obs, a, r, nobs, done)
                    agent.train_step()
                    obs = nobs
                agent.decay_epsilon()
            agent.epsilon = 0.0
            return agent
        return DQNAgent.load(ckpt)

    return get_baseline_policy(args.policy, seed=args.seed)


def main() -> None:
    parser = argparse.ArgumentParser(description="Food Rescue Dynamic Dispatch Demo")
    parser.add_argument(
        "--policy",
        type=str,
        default="dqn",
        choices=["dqn", "q_learning", "nearest", "fcfs", "random"],
        help="Dispatch policy to evaluate against Nearest Driver.",
    )
    parser.add_argument("--orders", type=int, default=100, help="Number of donation orders.")
    parser.add_argument("--drivers", type=int, default=20, help="Number of volunteer drivers.")
    parser.add_argument("--k", type=int, default=5, help="Top-k feasible drivers in action space.")
    parser.add_argument("--fresh-penalty", type=float, default=-15.0, help="Spoilage penalty for fresh food.")
    parser.add_argument("--reject-prob", type=float, default=0.10, help="Driver rejection probability.")
    parser.add_argument(
        "--regime", type=str, default="mixed", choices=["mixed", "quiet", "busy"], help="Arrival pattern."
    )
    parser.add_argument("--seed", type=int, default=42, help="Random seed.")
    parser.add_argument(
        "--train-episodes",
        type=int,
        default=0,
        help="Optional live training episodes (0 = load pre-trained checkpoint).",
    )
    parser.add_argument(
        "--with-cpsat", action="store_true", help="Also run Google OR-Tools CP-SAT upper-bound oracle."
    )
    args = parser.parse_args()

    t0 = time.time()
    nearest_pol = get_baseline_policy("nearest", seed=args.seed)
    nearest_metrics, _ = _run_episode(
        nearest_pol,
        args.orders,
        args.drivers,
        args.k,
        args.fresh_penalty,
        args.reject_prob,
        args.regime,
        args.seed,
    )

    target_pol = _load_or_train_rl(args)
    target_metrics, _ = _run_episode(
        target_pol,
        args.orders,
        args.drivers,
        args.k,
        args.fresh_penalty,
        args.reject_prob,
        args.regime,
        args.seed,
    )

    rows = [
        ("Nearest Driver (Baseline)", nearest_metrics),
        (f"{args.policy.upper()} (Selected)", target_metrics),
    ]

    if args.with_cpsat or args.orders <= 30:
        oracle_metrics = solve_cpsat_oracle(
            n_orders=args.orders,
            n_drivers=args.drivers,
            seed=args.seed,
            regime=args.regime,
            fresh_penalty=args.fresh_penalty,
            time_limit_sec=10.0,
        )
        rows.append(("CP-SAT (Offline Oracle)", oracle_metrics))

    print("\n" + "=" * 86)
    print(
        f" FOOD RESCUE DISPATCH DEMO | orders={args.orders}, drivers={args.drivers}, "
        f"k={args.k}, fresh_pen={args.fresh_penalty}, reject_p={args.reject_prob}, "
        f"regime={args.regime}, seed={args.seed}"
    )
    print("=" * 86)
    header = f"{'Policy':<28} | {'Fresh On-Time%':>14} | {'Wasted':>7} | {'Avg Delay':>9} | {'Km/Unit':>8} | {'Delivered%':>10}"
    print(header)
    print("-" * 86)
    for label, m in rows:
        print(
            f"{label:<28} | {m['fresh_on_time_pct']:>13.1f}% | {m['food_wasted_units']:>7.1f} | "
            f"{m['avg_delivery_time_min']:>7.1f} m | {m['km_per_unit']:>8.2f} | {m['overall_delivered_pct']:>9.1f}%"
        )
    print("=" * 86)
    print(f"Completed in {time.time() - t0:.2f}s")

    os.makedirs("results", exist_ok=True)
    out_json = os.path.join("results", f"demo_run_seed{args.seed}.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({"args": vars(args), "results": {lbl: m for lbl, m in rows}}, f, indent=2)

    # Save quick comparison bar chart
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    labels = [r[0] for r in rows]
    vals = [r[1]["fresh_on_time_pct"] for r in rows]
    colors = ["#1d3557", "#2a9d8f", "#e76f51"][: len(rows)]
    ax.bar(labels, vals, color=colors)
    ax.set_ylim(0, 108)
    ax.set_ylabel("Fresh Food Delivered On Time (%)")
    ax.set_title(f"Live Demo Comparison (orders={args.orders}, seed={args.seed})")
    fig.tight_layout()
    out_png = os.path.join("results", f"demo_run_seed{args.seed}.png")
    fig.savefig(out_png, dpi=150)
    plt.close(fig)
    print(f"Saved trace log to {out_json} and plot to {out_png}")


if __name__ == "__main__":
    main()
