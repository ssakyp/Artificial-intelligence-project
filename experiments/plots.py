"""Matplotlib chart generator for training curves, 30-seed benchmarks, regimes, and ablations.

Author: Zhashkeyev Aikhan
Module: DQN Architecture, Training & Evaluation Suite
"""

from __future__ import annotations

import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


plt.rcParams.update(
    {
        "font.size": 10,
        "axes.titlesize": 12,
        "axes.titleweight": "bold",
        "axes.grid": True,
        "grid.alpha": 0.25,
        "figure.dpi": 180,
    }
)


def _moving_avg(arr: list[float], w: int = 15) -> np.ndarray:
    s = pd.Series(arr)
    return s.rolling(window=w, min_periods=1).mean().to_numpy()


def generate_all_charts(results_dir: str = "results") -> None:
    charts_dir = os.path.join(results_dir, "charts")
    os.makedirs(charts_dir, exist_ok=True)

    # 1. Training curves
    curves_path = os.path.join(results_dir, "training_curves.json")
    if os.path.exists(curves_path):
        with open(curves_path, "r", encoding="utf-8") as f:
            curves = json.load(f)

        fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
        for key, label, col in [
            ("q_learning_20", "Tabular Q-Learning (20 orders)", "#264653"),
            ("dqn_100", "Pair-Scoring DQN (100 orders)", "#2a9d8f"),
            ("dqn_500", "Pair-Scoring DQN (500 orders)", "#e76f51"),
        ]:
            if key in curves:
                r = _moving_avg(curves[key]["rewards"], w=15)
                f_pct = _moving_avg(curves[key]["fresh_on_time_pct"], w=15)
                axes[0].plot(r, label=label, color=col, linewidth=2)
                axes[1].plot(f_pct, label=label, color=col, linewidth=2)

        axes[0].set_title("Episode Reward (15-ep Moving Avg)")
        axes[0].set_xlabel("Episode")
        axes[0].set_ylabel("Total Reward")
        axes[0].legend(fontsize=8)

        axes[1].set_title("Fresh Food Delivered On Time (%)")
        axes[1].set_xlabel("Episode")
        axes[1].set_ylabel("On-Time Rate (%)")
        axes[1].set_ylim(0, 105)
        axes[1].legend(fontsize=8)

        fig.tight_layout()
        fig.savefig(os.path.join(charts_dir, "training_curves.png"))
        plt.close(fig)

    # 2. Main 30-seed comparison (100 orders)
    sum_path = os.path.join(results_dir, "summary_30_seeds.csv")
    if os.path.exists(sum_path):
        df = pd.read_csv(sum_path)
        sub = df[df["n_orders"] == 100]
        policies = sub["policy"].tolist()
        colors = ["#8d99ae", "#457b9d", "#1d3557", "#2a9d8f", "#e76f51"][: len(policies)]

        fig, axes = plt.subplots(1, 3, figsize=(13, 4.3))
        metrics = [
            ("fresh_on_time_pct_mean", "fresh_on_time_pct_std", "Fresh Food On Time (%) ↑"),
            ("food_wasted_units_mean", "food_wasted_units_std", "Food Wasted (Units) ↓"),
            ("avg_delivery_time_min_mean", "avg_delivery_time_min_std", "Avg Delivery Time (min) ↓"),
        ]
        for ax, (m_col, s_col, title) in zip(axes, metrics):
            vals = sub[m_col].to_numpy()
            errs = sub[s_col].to_numpy()
            x = np.arange(len(policies))
            ax.bar(x, vals, yerr=errs, capsize=4, color=colors, alpha=0.9)
            ax.set_xticks(x)
            ax.set_xticklabels(policies, rotation=20, ha="right", fontsize=8.5)
            ax.set_title(title)

        fig.suptitle("30-Seed Benchmark Comparison (100 Orders, 20 Drivers)", fontweight="bold")
        fig.tight_layout()
        fig.savefig(os.path.join(charts_dir, "main_comparison_100.png"))
        plt.close(fig)

        # 5. Scaling across 20, 100, 500 orders
        fig, ax = plt.subplots(figsize=(7.5, 4.3))
        for pol, col in [
            ("Random", "#8d99ae"),
            ("FCFS", "#457b9d"),
            ("Nearest Driver", "#1d3557"),
            ("Pair-Scoring DQN", "#2a9d8f"),
        ]:
            p_df = df[df["policy"] == pol].sort_values("n_orders")
            if not p_df.empty:
                ax.errorbar(
                    p_df["n_orders"].astype(str),
                    p_df["fresh_on_time_pct_mean"],
                    yerr=p_df["fresh_on_time_pct_std"],
                    marker="o",
                    capsize=4,
                    linewidth=2,
                    label=pol,
                    color=col,
                )
        ax.set_title("Fresh Food On-Time Rate Across Problem Scales (30 Seeds)")
        ax.set_xlabel("Scenario Size (Orders)")
        ax.set_ylabel("Fresh Food Delivered On Time (%)")
        ax.set_ylim(0, 105)
        ax.legend()
        fig.tight_layout()
        fig.savefig(os.path.join(charts_dir, "scaling_20_100_500.png"))
        plt.close(fig)

    # 3. Quiet vs. Busy Regimes
    reg_path = os.path.join(results_dir, "summary_regimes.csv")
    if os.path.exists(reg_path):
        rdf = pd.read_csv(reg_path)
        fig, ax = plt.subplots(figsize=(7.5, 4.3))
        regimes = ["quiet", "busy"]
        pols = ["Nearest Driver", "Pair-Scoring DQN", "CP-SAT (Oracle)"]
        width = 0.25
        x = np.arange(len(regimes))
        for idx, (pol, col) in enumerate(zip(pols, ["#1d3557", "#2a9d8f", "#e76f51"])):
            sub = rdf[rdf["policy"] == pol].set_index("regime")
            vals = [sub.loc[r, "fresh_on_time_pct_mean"] if r in sub.index else 0 for r in regimes]
            errs = [sub.loc[r, "fresh_on_time_pct_std"] if r in sub.index else 0 for r in regimes]
            ax.bar(x + (idx - 1) * width, vals, width, yerr=errs, capsize=4, label=pol, color=col)
        ax.set_xticks(x)
        ax.set_xticklabels(["Quiet Hours (Uniform)", "Busy Hours (Rush Spikes)"])
        ax.set_ylabel("Fresh Food Delivered On Time (%)")
        ax.set_title("Quiet vs. Busy Hour Regime Analysis (100 Orders, 30 Seeds)")
        ax.set_ylim(0, 108)
        ax.legend()
        fig.tight_layout()
        fig.savefig(os.path.join(charts_dir, "regime_quiet_vs_busy.png"))
        plt.close(fig)

    # 4. Ablation study
    abl_path = os.path.join(results_dir, "summary_ablation.csv")
    if os.path.exists(abl_path):
        adf = pd.read_csv(abl_path)
        fig, ax = plt.subplots(figsize=(7.5, 4.2))
        x = np.arange(len(adf))
        cols = ["#2a9d8f", "#e9c46a", "#e76f51", "#1d3557"][: len(adf)]
        ax.bar(
            x,
            adf["fresh_on_time_pct_mean"],
            yerr=adf["fresh_on_time_pct_std"],
            capsize=4,
            color=cols,
        )
        ax.set_xticks(x)
        ax.set_xticklabels(adf["variant"], rotation=15, ha="right")
        ax.set_ylabel("Fresh Food Delivered On Time (%)")
        ax.set_title("Remove-One-Part Ablation Study (100 Orders, 30 Seeds)")
        ax.set_ylim(0, 105)
        fig.tight_layout()
        fig.savefig(os.path.join(charts_dir, "ablation_study.png"))
        plt.close(fig)

    print(f"Generated charts in {charts_dir}/", flush=True)


if __name__ == "__main__":
    generate_all_charts()
