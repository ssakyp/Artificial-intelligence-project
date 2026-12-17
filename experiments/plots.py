"""Publication-grade matplotlib chart generator (7 figures).

Author: Zhashkeyev Aikhan
Module: DQN Architecture, Training & Evaluation Suite
"""

from __future__ import annotations

import json
import os
from typing import Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from agents.dqn import DQNAgent
from baselines.heuristics import get_baseline_policy
from env.food_rescue_env import FoodRescueEnv


plt.rcParams.update(
    {
        "font.size": 10,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.grid": True,
        "grid.alpha": 0.25,
        "figure.dpi": 200,
    }
)


def _moving_avg(arr: list[float], w: int = 15) -> np.ndarray:
    s = pd.Series(arr)
    return s.rolling(window=w, min_periods=1).mean().to_numpy()


def _simulate_episode_details(policy, seed: int, regime: str = "mixed") -> Dict:
    env = FoodRescueEnv(n_orders=100, n_drivers=20, k=5, regime=regime, seed=seed)
    obs, _ = env.reset(seed=seed)
    done = False
    fresh_acts = [0, 0, 0]     # slot0, alt, wait
    nonfresh_acts = [0, 0, 0]  # slot0, alt, wait
    while not done:
        has_curr = env.has_actionable and bool(env.pending_indices)
        is_fresh = env.order_records[env.pending_indices[0]].order.perishable if has_curr else False
        action = policy.select_action(obs, env)
        if has_curr:
            bucket = 0 if action == 0 else (2 if action == env.k else 1)
            if is_fresh:
                fresh_acts[bucket] += 1
            else:
                nonfresh_acts[bucket] += 1
        obs, _, term, trunc, _ = env.step(action)
        done = term or trunc

    return {
        "env": env,
        "metrics": env.compute_metrics(),
        "fresh_acts": fresh_acts,
        "nonfresh_acts": nonfresh_acts,
    }


def _plot_spatial_dispatch_map(charts_dir: str, dqn_path: str = "checkpoints/dqn_100.pt", seed: int = 1002) -> None:
    if not os.path.exists(dqn_path):
        return
    dqn = DQNAgent.load(dqn_path)
    nearest = get_baseline_policy("nearest", seed=seed)

    res_near = _simulate_episode_details(nearest, seed=seed, regime="mixed")
    res_dqn = _simulate_episode_details(dqn, seed=seed, regime="mixed")

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.4), sharex=True, sharey=True)
    for ax, title, res in [
        (axes[0], "Nearest Driver (Myopic Baseline)", res_near),
        (axes[1], "Pair-Scoring DQN (Learned Lookahead)", res_dqn),
    ]:
        env: FoodRescueEnv = res["env"]
        m = res["metrics"]

        # Driver start hubs
        ax.scatter(
            [d.start_lon for d in env.drivers],
            [d.start_lat for d in env.drivers],
            marker="^",
            s=55,
            color="#1d3557",
            alpha=0.75,
            label="Driver Start Hubs",
            zorder=3,
        )

        # Delivery vectors & order outcomes
        del_fresh_x, del_fresh_y = [], []
        sp_fresh_x, sp_fresh_y = [], []
        nonfresh_x, nonfresh_y = [], []
        for rec in env.order_records:
            o = rec.order
            if rec.status == "delivered":
                if o.perishable:
                    ax.plot([o.p_lon, o.d_lon], [o.p_lat, o.d_lat], color="#2a9d8f", alpha=0.35, linewidth=1.1, zorder=2)
                    del_fresh_x.append(o.p_lon)
                    del_fresh_y.append(o.p_lat)
                else:
                    nonfresh_x.append(o.p_lon)
                    nonfresh_y.append(o.p_lat)
            else:
                if o.perishable:
                    sp_fresh_x.append(o.p_lon)
                    sp_fresh_y.append(o.p_lat)
                else:
                    nonfresh_x.append(o.p_lon)
                    nonfresh_y.append(o.p_lat)

        ax.scatter(nonfresh_x, nonfresh_y, s=22, color="#94a3b8", alpha=0.5, label="Non-Fresh Orders", zorder=2)
        ax.scatter(del_fresh_x, del_fresh_y, marker="*", s=110, color="#2a9d8f", edgecolor="#14281d", linewidth=0.5, label="Fresh Delivered", zorder=4)
        ax.scatter(sp_fresh_x, sp_fresh_y, marker="X", s=105, color="#dc2626", edgecolor="white", linewidth=0.6, label="Fresh Spoiled", zorder=5)

        ax.set_title(
            f"{title}\nFresh On-Time: {m['fresh_on_time_pct']:.1f}% | Wasted: {m['food_wasted_units']:.0f} u",
            fontsize=11,
        )
        ax.set_xlabel("Longitude (Pittsburgh)")
        ax.grid(True, alpha=0.25)

    axes[0].set_ylabel("Latitude (Pittsburgh)")
    handles, labels = axes[1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=4, frameon=True, fontsize=9)
    fig.suptitle(f"Spatial Food Rescue Dispatch Map (Seed {seed}, 100 Orders, 20 Drivers)", fontweight="bold", y=0.98)
    fig.tight_layout(rect=[0, 0.08, 1, 0.94])
    fig.savefig(os.path.join(charts_dir, "spatial_dispatch_map.png"))
    plt.close(fig)


def _plot_rush_hour_and_behavior(charts_dir: str, dqn_path: str = "checkpoints/dqn_100.pt") -> None:
    if not os.path.exists(dqn_path):
        return
    dqn = DQNAgent.load(dqn_path)
    nearest = get_baseline_policy("nearest", seed=1000)

    seeds = list(range(1000, 1030))
    bins = np.arange(480, 1081, 30)  # 30-min bins from 08:00 to 18:00
    arr_counts = np.zeros(len(bins) - 1)
    spoil_near = np.zeros(len(bins) - 1)
    spoil_dqn = np.zeros(len(bins) - 1)

    for s in seeds:
        rn = _simulate_episode_details(nearest, seed=s, regime="mixed")
        rd = _simulate_episode_details(dqn, seed=s, regime="mixed")
        arrs = [r.order.arrival_time for r in rn["env"].order_records]
        arr_counts += np.histogram(arrs, bins=bins)[0]

        sn_times = [r.order.deadline - r.order.trip_minutes for r in rn["env"].order_records if r.order.perishable and r.status != "delivered"]
        sd_times = [r.order.deadline - r.order.trip_minutes for r in rd["env"].order_records if r.order.perishable and r.status != "delivered"]
        spoil_near += np.histogram(sn_times, bins=bins)[0]
        spoil_dqn += np.histogram(sd_times, bins=bins)[0]

    arr_counts /= len(seeds)
    cum_spoil_near = np.cumsum(spoil_near) / len(seeds)
    cum_spoil_dqn = np.cumsum(spoil_dqn) / len(seeds)

    # Action breakdown across 30 seeds for Quiet vs Busy
    act_rows = []
    for reg_label, reg in [("Quiet", "quiet"), ("Busy", "busy")]:
        nf_tot = np.zeros(3)
        fr_tot = np.zeros(3)
        for s in seeds:
            res = _simulate_episode_details(dqn, seed=s, regime=reg)
            nf_tot += np.array(res["nonfresh_acts"])
            fr_tot += np.array(res["fresh_acts"])
        nf_pct = 100.0 * nf_tot / max(1.0, nf_tot.sum())
        fr_pct = 100.0 * fr_tot / max(1.0, fr_tot.sum())
        act_rows.append((f"{reg_label} · Fresh Orders", fr_pct))
        act_rows.append((f"{reg_label} · Non-Fresh", nf_pct))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 4.6))

    # Panel 1: Rush-hour arrivals & cumulative spoilage
    bin_centers = (bins[:-1] + bins[1:]) / 2.0
    ax1.bar(bin_centers, arr_counts, width=24, color="#cbd5e1", alpha=0.8, label="Order Arrivals / 30 min")
    ax1_r = ax1.twinx()
    ax1_r.plot(bin_centers, cum_spoil_near, marker="o", linewidth=2.2, color="#1d3557", label="Cum. Spoiled Fresh (Nearest)")
    ax1_r.plot(bin_centers, cum_spoil_dqn, marker="s", linewidth=2.4, color="#e76f51", label="Cum. Spoiled Fresh (DQN)")

    x_ticks = [480, 600, 720, 840, 960, 1080]
    ax1.set_xticks(x_ticks)
    ax1.set_xticklabels([f"{h//60:02d}:00" for h in x_ticks])
    ax1.set_xlabel("Time of Day")
    ax1.set_ylabel("Mean Arrivals / 30 min", color="#475569")
    ax1_r.set_ylabel("Cumulative Fresh Spoiled (Orders)", color="#1e293b")
    ax1.set_title("Rush-Hour Arrival Spikes & Fresh Spoilage (30 Seeds)")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1_r.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8)

    # Panel 2: Action selection breakdown
    y_labels = [r[0] for r in act_rows]
    slot0 = np.array([r[1][0] for r in act_rows])
    alt = np.array([r[1][1] for r in act_rows])
    defer = np.array([r[1][2] for r in act_rows])
    y = np.arange(len(y_labels))

    ax2.barh(y, slot0, color="#1d3557", label="Slot 0 (Nearest Driver)")
    ax2.barh(y, alt, left=slot0, color="#2a9d8f", label="Slots 1..k-1 (Alt Driver)")
    ax2.barh(y, defer, left=slot0 + alt, color="#e9c46a", label="Action k (Defer / Wait)")
    for yi, (s0, al, df_v) in enumerate(zip(slot0, alt, defer)):
        if s0 > 12:
            ax2.text(s0 / 2, yi, f"{s0:.0f}%", va="center", ha="center", color="white", fontsize=8.5, fontweight="bold")
        if df_v > 10:
            ax2.text(s0 + al + df_v / 2, yi, f"{df_v:.0f}%", va="center", ha="center", color="#1e293b", fontsize=8.5, fontweight="bold")
    ax2.set_yticks(y)
    ax2.set_yticklabels(y_labels, fontsize=9)
    ax2.set_xlim(0, 100)
    ax2.set_ylim(-0.6, len(y_labels) - 0.15)
    ax2.set_xlabel("Action Share (%)")
    ax2.set_title("What DQN Learned: Strategic Non-Fresh Deferral", pad=26)
    ax2.legend(loc="upper center", bbox_to_anchor=(0.5, 1.13), ncol=3, frameon=False, fontsize=7.8)

    fig.tight_layout()
    fig.savefig(os.path.join(charts_dir, "rush_hour_and_behavior.png"))
    plt.close(fig)


def generate_all_charts(results_dir: str = "results") -> None:
    charts_dir = os.path.join(results_dir, "charts")
    os.makedirs(charts_dir, exist_ok=True)

    # 1. Training curves
    curves_path = os.path.join(results_dir, "training_curves.json")
    if os.path.exists(curves_path):
        with open(curves_path, "r", encoding="utf-8") as f:
            curves = json.load(f)

        fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.3))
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

    # 2. Main 30-seed comparison (100 orders, 4 panels)
    sum_path = os.path.join(results_dir, "summary_30_seeds.csv")
    if os.path.exists(sum_path):
        df = pd.read_csv(sum_path)
        sub = df[df["n_orders"] == 100]
        policies = sub["policy"].tolist()
        palette = {
            "CP-SAT (Oracle)": "#64748b",
            "Random": "#94a3b8",
            "FCFS": "#457b9d",
            "Nearest Driver": "#1d3557",
            "Pair-Scoring DQN": "#e76f51",
        }
        colors = [palette.get(p, "#2a9d8f") for p in policies]

        fig, axes = plt.subplots(1, 4, figsize=(15, 4.4))
        metrics = [
            ("fresh_on_time_pct_mean", "fresh_on_time_pct_std", "Fresh Food On Time (%) ↑"),
            ("food_wasted_units_mean", "food_wasted_units_std", "Food Wasted (Units) ↓"),
            ("avg_delivery_time_min_mean", "avg_delivery_time_min_std", "Avg Delivery Time (min) ↓"),
            ("gap_to_cpsat_pct_mean", "gap_to_cpsat_pct_std", "Gap to CP-SAT (%) ↓"),
        ]
        for ax, (m_col, s_col, title) in zip(axes, metrics):
            vals = sub[m_col].to_numpy()
            errs = sub[s_col].to_numpy()
            x = np.arange(len(policies))
            bars = ax.bar(x, vals, yerr=errs, capsize=3.5, color=colors, alpha=0.92)
            top_lim = float(max(vals + errs)) * 1.24 + 1.0
            for b, v, e in zip(bars, vals, errs):
                ax.text(b.get_x() + b.get_width() / 2, v + e + top_lim * 0.02, f"{v:.1f}", ha="center", va="bottom", fontsize=7.5, fontweight="bold")
            ax.set_xticks(x)
            ax.set_xticklabels(policies, rotation=22, ha="right", fontsize=8)
            ax.set_title(title, fontsize=10.5)
            ax.set_ylim(0, top_lim)

        fig.suptitle("30-Seed Benchmark Comparison (100 Orders, 20 Drivers)", fontweight="bold")
        fig.tight_layout()
        fig.savefig(os.path.join(charts_dir, "main_comparison_100.png"))
        plt.close(fig)

        # 5. Scaling across 20, 100, 500 orders
        fig, ax = plt.subplots(figsize=(7.8, 4.4))
        for pol, col in [
            ("Random", "#94a3b8"),
            ("FCFS", "#457b9d"),
            ("Nearest Driver", "#1d3557"),
            ("Pair-Scoring DQN", "#e76f51"),
        ]:
            p_df = df[df["policy"] == pol].sort_values("n_orders")
            if not p_df.empty:
                ax.errorbar(
                    p_df["n_orders"].astype(str),
                    p_df["fresh_on_time_pct_mean"],
                    yerr=p_df["fresh_on_time_pct_std"],
                    marker="o",
                    capsize=4,
                    linewidth=2.2,
                    label=pol,
                    color=col,
                )
        ax.set_title("Fresh Food On-Time Rate Across Problem Scales (30 Seeds)")
        ax.set_xlabel("Scenario Size (Orders)")
        ax.set_ylabel("Fresh Food Delivered On Time (%)")
        ax.set_ylim(0, 108)
        ax.legend()
        fig.tight_layout()
        fig.savefig(os.path.join(charts_dir, "scaling_20_100_500.png"))
        plt.close(fig)

    # 3. Quiet vs. Busy Regimes
    reg_path = os.path.join(results_dir, "summary_regimes.csv")
    if os.path.exists(reg_path):
        rdf = pd.read_csv(reg_path)
        fig, ax = plt.subplots(figsize=(8.0, 4.4))
        regimes = ["quiet", "busy"]
        pols = ["Nearest Driver", "Pair-Scoring DQN", "CP-SAT (Oracle)"]
        width = 0.24
        x = np.arange(len(regimes))
        for idx, (pol, col) in enumerate(zip(pols, ["#1d3557", "#e76f51", "#64748b"])):
            sub = rdf[rdf["policy"] == pol].set_index("regime")
            vals = [sub.loc[r, "fresh_on_time_pct_mean"] if r in sub.index else 0 for r in regimes]
            errs = [sub.loc[r, "fresh_on_time_pct_std"] if r in sub.index else 0 for r in regimes]
            bars = ax.bar(x + (idx - 1) * width, vals, width, yerr=errs, capsize=4, label=pol, color=col)
            for b, v, e in zip(bars, vals, errs):
                ax.text(b.get_x() + b.get_width() / 2, v + e + 1.8, f"{v:.1f}%", ha="center", fontsize=8.5, fontweight="bold")
        ax.set_xticks(x)
        ax.set_xticklabels(["Quiet Hours (Uniform)", "Busy Hours (Rush Spikes)"])
        ax.set_ylabel("Fresh Food Delivered On Time (%)")
        ax.set_title("Quiet vs. Busy Hour Regime Analysis (100 Orders, 30 Seeds)")
        ax.set_ylim(0, 118)
        ax.legend()
        fig.tight_layout()
        fig.savefig(os.path.join(charts_dir, "regime_quiet_vs_busy.png"))
        plt.close(fig)

    # 4. Ablation study (2 panels: Fresh On-Time % and Food Wasted)
    abl_path = os.path.join(results_dir, "summary_ablation.csv")
    if os.path.exists(abl_path):
        adf = pd.read_csv(abl_path)
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.2))
        x = np.arange(len(adf))
        cols = ["#e76f51", "#e9c46a", "#94a3b8", "#1d3557"][: len(adf)]
        b1 = ax1.bar(x, adf["fresh_on_time_pct_mean"], yerr=adf["fresh_on_time_pct_std"], capsize=4, color=cols)
        for b, v, e in zip(b1, adf["fresh_on_time_pct_mean"], adf["fresh_on_time_pct_std"]):
            ax1.text(b.get_x() + b.get_width() / 2, v + e + 2.0, f"{v:.1f}%", ha="center", fontsize=8.5, fontweight="bold")
        ax1.set_xticks(x)
        ax1.set_xticklabels(adf["variant"], rotation=15, ha="right", fontsize=8.5)
        ax1.set_ylabel("Fresh On-Time (%) ↑")
        ax1.set_title("Ablation: Fresh Food On-Time Rate")
        ax1.set_ylim(0, 112)

        b2 = ax2.bar(x, adf["food_wasted_units_mean"], yerr=adf["food_wasted_units_std"], capsize=4, color=cols)
        for b, v, e in zip(b2, adf["food_wasted_units_mean"], adf["food_wasted_units_std"]):
            ax2.text(b.get_x() + b.get_width() / 2, v + e + 1.0, f"{v:.1f}", ha="center", fontsize=8.5, fontweight="bold")
        ax2.set_xticks(x)
        ax2.set_xticklabels(adf["variant"], rotation=15, ha="right", fontsize=8.5)
        ax2.set_ylabel("Food Wasted (Units) ↓")
        ax2.set_title("Ablation: Total Food Wasted")
        ax2.set_ylim(0, max(adf["food_wasted_units_mean"] + adf["food_wasted_units_std"]) * 1.25 + 2)

        fig.suptitle("Remove-One-Part Ablation Study (100 Orders, 30 Seeds)", fontweight="bold")
        fig.tight_layout()
        fig.savefig(os.path.join(charts_dir, "ablation_study.png"))
        plt.close(fig)

    # 6 & 7. Spatial map and rush-hour behavior
    _plot_spatial_dispatch_map(charts_dir)
    _plot_rush_hour_and_behavior(charts_dir)

    print(f"Generated all 7 charts in {charts_dir}/", flush=True)


if __name__ == "__main__":
    generate_all_charts()
