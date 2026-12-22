"""30-seed evaluation, regime comparison (quiet vs. busy), and ablation runner.

Author: Zhashkeyev Aikhan
Module: DQN Architecture, Training & Evaluation Suite
"""

from __future__ import annotations

import os
from typing import Any, Dict, List

import numpy as np
import pandas as pd

from agents.dqn import DQNAgent
from agents.q_learning import TabularQLearningAgent
from baselines.heuristics import get_baseline_policy
from env.conditions import ConditionSettings
from env.cpsat_oracle import solve_cpsat_oracle
from env.food_rescue_env import FoodRescueEnv


EVAL_SEEDS = list(range(1000, 1030))  # 30 held-out random seeds


def run_policy_episode(
    policy: Any,
    n_orders: int,
    n_drivers: int,
    seed: int,
    regime: str = "mixed",
    k: int = 5,
    reject_prob: float = 0.10,
    fresh_penalty: float = -15.0,
    include_freshness_feature: bool = True,
    conditions: ConditionSettings | None = None,
) -> Dict[str, float]:
    env = FoodRescueEnv(
        n_orders=n_orders,
        n_drivers=n_drivers,
        k=k,
        fresh_penalty=fresh_penalty,
        reject_prob=reject_prob,
        regime=regime,
        seed=seed,
        include_freshness_feature=include_freshness_feature,
        conditions=conditions,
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
    tot_acts = max(1, sum(env.action_counts))
    metrics["slot0_pct"] = round(100.0 * env.action_counts[0] / tot_acts, 2)
    metrics["alt_driver_pct"] = round(100.0 * sum(env.action_counts[1:k]) / tot_acts, 2)
    metrics["wait_pct"] = round(100.0 * env.action_counts[k] / tot_acts, 2)
    return metrics


def summarize_results(df: pd.DataFrame, group_cols: List[str]) -> pd.DataFrame:
    metric_cols = [
        "fresh_on_time_pct",
        "food_wasted_units",
        "avg_delivery_time_min",
        "km_per_unit",
        "gap_to_cpsat_pct",
        "overall_delivered_pct",
        "episode_reward",
        "slot0_pct",
        "alt_driver_pct",
        "wait_pct",
    ]
    rows = []
    for keys, grp in df.groupby(group_cols, sort=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        row = {col: val for col, val in zip(group_cols, keys)}
        for m in metric_cols:
            if m in grp.columns:
                vals = grp[m].dropna()
                row[f"{m}_mean"] = round(float(vals.mean()), 2) if len(vals) else np.nan
                row[f"{m}_std"] = round(float(vals.std(ddof=1)), 2) if len(vals) > 1 else 0.0
                row[f"{m}_fmt"] = (
                    f"{row[f'{m}_mean']:.2f} ± {row[f'{m}_std']:.2f}"
                    if len(vals)
                    else "N/A"
                )
        rows.append(row)
    return pd.DataFrame(rows)


def evaluate_scale(
    n_orders: int,
    n_drivers: int,
    policies: Dict[str, Any],
    run_cpsat: bool = True,
    regime: str = "mixed",
) -> pd.DataFrame:
    records = []
    cpsat_cache: Dict[int, Dict[str, float]] = {}

    if run_cpsat:
        for s in EVAL_SEEDS:
            cpsat_cache[s] = solve_cpsat_oracle(
                n_orders=n_orders,
                n_drivers=n_drivers,
                seed=s,
                regime=regime,
                time_limit_sec=2.0 if n_orders >= 100 else 5.0,
            )
            rec = dict(cpsat_cache[s])
            rec.update({"seed": s, "policy": "CP-SAT (Oracle)", "n_orders": n_orders, "regime": regime})
            rec["gap_to_cpsat_pct"] = 0.0
            rec["episode_reward"] = np.nan
            records.append(rec)

    for pname, pol_obj in policies.items():
        for s in EVAL_SEEDS:
            pol = pol_obj(s) if callable(pol_obj) else pol_obj
            m = run_policy_episode(pol, n_orders=n_orders, n_drivers=n_drivers, seed=s, regime=regime)
            if run_cpsat and s in cpsat_cache:
                oracle_units = max(1.0, cpsat_cache[s]["total_delivered_units"])
                gap = max(0.0, 100.0 * (oracle_units - m["total_delivered_units"]) / oracle_units)
                m["gap_to_cpsat_pct"] = round(gap, 2)
            else:
                m["gap_to_cpsat_pct"] = np.nan
            m.update({"seed": s, "policy": pname, "n_orders": n_orders, "regime": regime})
            records.append(m)

    return pd.DataFrame(records)


def main() -> None:
    os.makedirs("results", exist_ok=True)

    q_agent = TabularQLearningAgent.load("checkpoints/q_table_20.pkl")
    dqn_100 = DQNAgent.load("checkpoints/dqn_100.pt")
    dqn_500 = DQNAgent.load("checkpoints/dqn_500.pt")
    dqn_no_feat = DQNAgent.load("checkpoints/dqn_100_no_fresh_feat.pt")
    dqn_no_pen = DQNAgent.load("checkpoints/dqn_100_no_spoil_pen.pt")

    print("=== 1. Evaluating 20-order benchmark (30 seeds) ===", flush=True)
    df_20 = evaluate_scale(
        20,
        5,
        policies={
            "Random": lambda s: get_baseline_policy("random", seed=s),
            "FCFS": lambda s: get_baseline_policy("fcfs", seed=s),
            "Nearest Driver": lambda s: get_baseline_policy("nearest", seed=s),
            "Tabular Q-Learning": q_agent,
            "Pair-Scoring DQN": dqn_100,
        },
        run_cpsat=True,
    )
    df_20.to_csv("results/eval_20_orders.csv", index=False)

    print("=== 2. Evaluating 100-order benchmark (30 seeds) ===", flush=True)
    df_100 = evaluate_scale(
        100,
        20,
        policies={
            "Random": lambda s: get_baseline_policy("random", seed=s),
            "FCFS": lambda s: get_baseline_policy("fcfs", seed=s),
            "Nearest Driver": lambda s: get_baseline_policy("nearest", seed=s),
            "Pair-Scoring DQN": dqn_100,
        },
        run_cpsat=True,
    )
    df_100.to_csv("results/eval_100_orders.csv", index=False)

    print("=== 3. Evaluating 500-order benchmark (30 seeds) ===", flush=True)
    df_500 = evaluate_scale(
        500,
        50,
        policies={
            "Random": lambda s: get_baseline_policy("random", seed=s),
            "FCFS": lambda s: get_baseline_policy("fcfs", seed=s),
            "Nearest Driver": lambda s: get_baseline_policy("nearest", seed=s),
            "Pair-Scoring DQN": dqn_500,
        },
        run_cpsat=False,
    )
    df_500.to_csv("results/eval_500_orders.csv", index=False)

    all_main = pd.concat([df_20, df_100, df_500], ignore_index=True)
    summary_main = summarize_results(all_main, ["n_orders", "policy"])
    summary_main.to_csv("results/summary_30_seeds.csv", index=False)

    print("=== 4. Quiet vs. Busy Regime Comparison (100 orders, 30 seeds) ===", flush=True)
    regime_dfs = []
    for reg in ["quiet", "busy"]:
        rdf = evaluate_scale(
            100,
            20,
            policies={
                "Nearest Driver": lambda s: get_baseline_policy("nearest", seed=s),
                "Pair-Scoring DQN": dqn_100,
            },
            run_cpsat=True,
            regime=reg,
        )
        regime_dfs.append(rdf)
    df_regimes = pd.concat(regime_dfs, ignore_index=True)
    df_regimes.to_csv("results/eval_regimes_100.csv", index=False)
    summarize_results(df_regimes, ["regime", "policy"]).to_csv("results/summary_regimes.csv", index=False)

    print("=== 5. Remove-One-Part Ablation Study (100 orders, 30 seeds) ===", flush=True)
    ablation_records = []
    ablation_configs = [
        ("Full DQN", dqn_100, True),
        ("No Freshness Feature", dqn_no_feat, False),
        ("No Spoilage Penalty", dqn_no_pen, True),
        ("Nearest Driver", get_baseline_policy("nearest"), True),
    ]
    for label, pol, inc_fresh in ablation_configs:
        for s in EVAL_SEEDS:
            m = run_policy_episode(
                pol,
                n_orders=100,
                n_drivers=20,
                seed=s,
                regime="mixed",
                include_freshness_feature=inc_fresh,
            )
            m.update({"seed": s, "variant": label})
            ablation_records.append(m)
    df_ablation = pd.DataFrame(ablation_records)
    df_ablation.to_csv("results/eval_ablation_100.csv", index=False)
    summarize_results(df_ablation, ["variant"]).to_csv("results/summary_ablation.csv", index=False)

    print("\n--- Summary (All Scales, 30 Seeds) ---")
    print(
        summary_main[
            ["n_orders", "policy", "fresh_on_time_pct_fmt", "food_wasted_units_fmt", "avg_delivery_time_min_fmt", "km_per_unit_fmt", "gap_to_cpsat_pct_fmt"]
        ].to_string(index=False),
        flush=True,
    )
    print("\n--- Regimes (100 Orders, 30 Seeds) ---")
    reg_sum = pd.read_csv("results/summary_regimes.csv")
    print(
        reg_sum[
            ["regime", "policy", "fresh_on_time_pct_fmt", "food_wasted_units_fmt", "gap_to_cpsat_pct_fmt"]
        ].to_string(index=False),
        flush=True,
    )
    print("\n--- Ablations (100 Orders, 30 Seeds) ---")
    abl_sum = pd.read_csv("results/summary_ablation.csv")
    print(
        abl_sum[
            ["variant", "fresh_on_time_pct_fmt", "food_wasted_units_fmt", "wait_pct_fmt"]
        ].to_string(index=False),
        flush=True,
    )


if __name__ == "__main__":
    main()
