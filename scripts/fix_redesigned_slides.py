"""Upgrade Learning to Dispatch Rescued Food-redesigned.pptx for Final Defense:
- Slide 1: Executive cover with 3 dark-glass KPI stat cards (+36.2 pp, 82.8% vs 39.7%, 20->500)
- Slide 2: Aligned 3-module cards + updated FoodRescue AI Command Center & AI Lab banner
- Slide 4 & 6: Shorter, sharper research claim & scannable MDP formulation
- Slide 9: 3-KPI headline strip + cleaner 5-metric 30-seed benchmark table
- Slide 10: Fixed Quiet vs. Busy chart (badges fit neatly inside bars) + punchier callouts
- Slide 11: Ablation drop pills (-17.0 pp, -29.5 pp) + Scaling +39.0 pp callout + Q-Learning
- Slide 12: Fixed legend overlap in Panel A + -73% spoilage badge + sharper deferral summary
- Slide 13: Symmetric 2x2 Critical Reflection cards with crisp honest flaws
- Slide 14: Ethics & Safety + Empirical Fairness Cap proof (Gini 0.30 -> 0.25, 82.3% fresh kept)
- Slide 15: Updated dark finale with new simplified Command Center screenshot & 4-step live playbook
- Slides 2-14: Consistent subtle slide footer & slide numbers (02 / 15 .. 14 / 15)
"""

from __future__ import annotations

import os
import shutil
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt

from agents.dqn import DQNAgent
from baselines.heuristics import get_baseline_policy
from env.food_rescue_env import FoodRescueEnv


NAVY = "#1B365D"
ORANGE = "#C84B13"
TEAL = "#0F766E"
SLATE = "#64748B"
AMBER = "#D97706"
BLUE_GRAY = "#94A3B8"
GOLD = "#E9C46A"


def _make_slide9_chart(out_path: str) -> None:
    df = pd.read_csv("results/summary_30_seeds.csv")
    sub = df[df["n_orders"] == 100].copy()
    order = ["CP-SAT (Oracle)", "Pair-Scoring DQN", "Nearest Driver", "Random", "FCFS"]
    sub["policy"] = pd.Categorical(sub["policy"], categories=order, ordered=True)
    sub = sub.sort_values("policy")

    fig, ax = plt.subplots(figsize=(12.0, 4.15), dpi=260)
    fig.patch.set_facecolor("white")
    ax.axis("off")

    headers = [
        "POLICY",
        "FRESH ON TIME (%) ↑",
        "WASTED (UNITS) ↓",
        "AVG TIME ↓",
        "KM / UNIT ↓",
        "CP-SAT GAP ↓",
    ]
    col_x = [0.012, 0.205, 0.495, 0.642, 0.772, 0.890]

    for cx, hdr in zip(col_x, headers):
        ax.text(cx, 0.92, hdr, fontsize=9.2, fontweight="bold", color="#475569")
    ax.plot([0.01, 0.99], [0.86, 0.86], color="#1E293B", linewidth=1.6)

    y_positions = [0.735, 0.575, 0.415, 0.255, 0.095]
    for y, (_, r) in zip(y_positions, sub.iterrows()):
        pol = str(r["policy"])
        is_dqn = pol == "Pair-Scoring DQN"
        is_oracle = pol == "CP-SAT (Oracle)"
        if is_dqn:
            ax.axhspan(y - 0.070, y + 0.075, xmin=0.01, xmax=0.99, color="#FFF3E8", zorder=0)

        txt_col = ORANGE if is_dqn else (TEAL if is_oracle else "#1E293B")
        bar_col = ORANGE if is_dqn else (TEAL if is_oracle else (NAVY if pol == "Nearest Driver" else BLUE_GRAY))
        fw = "bold" if (is_dqn or is_oracle or pol == "Nearest Driver") else "normal"

        ax.text(
            col_x[0],
            y,
            pol,
            fontsize=11.0,
            fontweight="bold" if (is_dqn or is_oracle) else fw,
            color=txt_col,
            va="center",
        )

        # Fresh On-Time horizontal bar + exact mean ± std
        mean_f = float(r["fresh_on_time_pct_mean"])
        bar_w = 0.135
        ax.barh(y, bar_w, left=col_x[1], height=0.052, color="#E2E8F0", zorder=1)
        ax.barh(y, bar_w * (mean_f / 100.0), left=col_x[1], height=0.052, color=bar_col, zorder=2)
        ax.text(
            col_x[1] + bar_w + 0.012,
            y,
            f"{r['fresh_on_time_pct_mean']:.2f} ± {r['fresh_on_time_pct_std']:.2f}%",
            fontsize=10.2,
            fontweight="bold",
            color=txt_col,
            va="center",
        )

        ax.text(col_x[2], y, r["food_wasted_units_fmt"], fontsize=10.0, fontweight=fw, color=txt_col, va="center")
        ax.text(
            col_x[3],
            y,
            f"{r['avg_delivery_time_min_mean']:.1f} ± {r['avg_delivery_time_min_std']:.1f} m",
            fontsize=10.0,
            fontweight=fw,
            color=txt_col,
            va="center",
        )
        ax.text(
            col_x[4],
            y,
            f"{r['km_per_unit_mean']:.2f} ± {r['km_per_unit_std']:.2f}",
            fontsize=10.0,
            fontweight=fw,
            color=txt_col,
            va="center",
        )
        ax.text(col_x[5], y, f"{r['gap_to_cpsat_pct_fmt']}%", fontsize=10.0, fontweight=fw, color=txt_col, va="center")
        ax.plot([0.01, 0.99], [y - 0.075, y - 0.075], color="#E2E8F0", linewidth=0.8)

    ax.text(
        0.012,
        -0.04,
        "Mean ± std over 30 held-out seeds (1000–1029) · Mixed regime · 100 orders, 20 drivers, 10% driver decline rate.",
        fontsize=8.8,
        color="#64748B",
        va="center",
    )
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.09, 0.98)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.98, bottom=0.04)
    fig.savefig(out_path, dpi=260)
    plt.close(fig)


def _make_slide10_chart(out_path: str) -> None:
    rdf = pd.read_csv("results/summary_regimes.csv")
    regimes = ["quiet", "busy"]
    pols = [
        ("Nearest Driver", NAVY),
        ("Pair-Scoring DQN", ORANGE),
        ("CP-SAT (Oracle)", TEAL),
    ]

    fig, ax = plt.subplots(figsize=(11.4, 4.05), dpi=260)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    x = np.arange(len(regimes))
    width = 0.255
    bar_positions = {}
    for idx, (pol, col) in enumerate(pols):
        sub = rdf[rdf["policy"] == pol].set_index("regime")
        vals = [float(sub.loc[r, "fresh_on_time_pct_mean"]) for r in regimes]
        xs = x + (idx - 1) * (width + 0.028)
        bars = ax.bar(xs, vals, width, label=pol, color=col, zorder=3)
        bar_positions[pol] = (xs, vals)
        for b, v in zip(bars, vals):
            ax.text(
                b.get_x() + b.get_width() / 2,
                v + 2.2,
                f"{v:.2f}%",
                ha="center",
                va="bottom",
                fontsize=10.8,
                fontweight="bold",
                color=col,
            )

    # Compact gain pills cleanly INSIDE the orange DQN bars (zero overflow!)
    for i, delta_text in enumerate(["+16.0 pp", "+43.1 pp"]):
        dqn_x = bar_positions["Pair-Scoring DQN"][0][i]
        dqn_y = bar_positions["Pair-Scoring DQN"][1][i]
        ax.text(
            dqn_x,
            dqn_y * 0.54,
            f"{delta_text}\nvs. Nearest",
            ha="center",
            va="center",
            fontsize=9.0,
            fontweight="bold",
            color="white",
            bbox=dict(boxstyle="round,pad=0.32", facecolor="#9A3412", edgecolor="none", alpha=0.92),
            zorder=4,
        )

    ax.set_xticks(x)
    ax.set_xticklabels(["Quiet Hours (Uniform Arrivals)", "Busy Hours (Rush-Hour Spikes)"], fontsize=11.4, fontweight="bold", color="#1E293B")
    ax.set_ylim(0, 118)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=9.5, color="#475569")
    ax.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.set_title("FRESH FOOD DELIVERED ON TIME (%) — 30 HELD-OUT SEEDS", loc="left", fontsize=10.0, fontweight="bold", color="#475569", pad=26)
    ax.legend(loc="upper right", bbox_to_anchor=(1.0, 1.15), frameon=False, ncol=3, fontsize=10.2)

    fig.tight_layout()
    fig.savefig(out_path, dpi=260)
    plt.close(fig)


def _make_slide11_charts(out_abl: str, out_scale: str) -> None:
    adf = pd.read_csv("results/summary_ablation.csv")
    order = ["Full DQN", "No Freshness Feature", "No Spoilage Penalty", "Nearest Driver"]
    labels = ["Full DQN", "No Freshness", "No Spoilage", "Nearest"]
    cols = [ORANGE, AMBER, BLUE_GRAY, NAVY]
    adf_idx = adf.set_index("variant")
    vals = [float(adf_idx.loc[k, "fresh_on_time_pct_mean"]) for k in order]
    drops = [None, "−17.0 pp", "−29.5 pp", "−36.2 pp"]

    fig, ax = plt.subplots(figsize=(5.7, 3.7), dpi=260)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    x = np.arange(len(labels))
    bars = ax.bar(x, vals, width=0.56, color=cols, zorder=3)
    for b, v, col, drop in zip(bars, vals, cols, drops):
        cx = b.get_x() + b.get_width() / 2
        ax.text(cx, v + 2.2, f"{v:.2f}%", ha="center", va="bottom", fontsize=9.8, fontweight="bold", color=col)
        if drop:
            ax.text(
                cx,
                v * 0.52,
                drop,
                ha="center",
                va="center",
                fontsize=8.6,
                fontweight="bold",
                color="white",
                bbox=dict(boxstyle="round,pad=0.25", facecolor="#0F172A", edgecolor="none", alpha=0.45),
                zorder=4,
            )
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.6, fontweight="bold", color="#1E293B")
    ax.set_ylim(0, 108)
    ax.set_yticks([0, 50, 100])
    ax.set_yticklabels(["0%", "50%", "100%"], fontsize=9, color="#475569")
    ax.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.set_title("A. REMOVE-ONE-PART ABLATION (100 ORDERS)", loc="left", fontsize=9.4, fontweight="bold", color="#334155", pad=12)
    fig.tight_layout()
    fig.savefig(out_abl, dpi=260)
    plt.close(fig)

    # Panel B: Scaling across 20, 100, 500 + Tabular Q-Learning at 20 orders + +39 pp callout
    df = pd.read_csv("results/summary_30_seeds.csv")
    fig, ax = plt.subplots(figsize=(5.7, 3.7), dpi=260)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    scales = [20, 100, 500]
    x_pos = np.arange(len(scales))
    for pol, col, lw, zorder in [
        ("Random", BLUE_GRAY, 1.7, 2),
        ("FCFS", "#457B9D", 1.7, 3),
        ("Nearest Driver", NAVY, 2.5, 4),
        ("Pair-Scoring DQN", ORANGE, 2.8, 5),
    ]:
        sub = df[df["policy"] == pol].set_index("n_orders")
        y = [float(sub.loc[s, "fresh_on_time_pct_mean"]) for s in scales]
        ax.plot(x_pos, y, marker="o", markersize=6.8, linewidth=lw, color=col, label=pol, zorder=zorder)
        if pol == "Pair-Scoring DQN":
            offsets = [(0, -14), (0, 8), (0, 8)]
            for xi, yi, (dx, dy) in zip(x_pos, y, offsets):
                ax.annotate(
                    f"{yi:.2f}%",
                    (xi, yi),
                    xytext=(dx, dy),
                    textcoords="offset points",
                    ha="center",
                    fontsize=8.8,
                    fontweight="bold",
                    color=col,
                )
        elif pol == "Nearest Driver":
            offsets = [(0, -16), (0, 9), (0, -16)]
            for xi, yi, (dx, dy) in zip(x_pos, y, offsets):
                ax.annotate(
                    f"{yi:.2f}%",
                    (xi, yi),
                    xytext=(dx, dy),
                    textcoords="offset points",
                    ha="center",
                    fontsize=8.6,
                    fontweight="bold",
                    color=col,
                    bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.88),
                )

    # Highlight +39.0 pp gap at 500 orders cleanly
    ax.annotate(
        "",
        xy=(2.08, 64.0),
        xytext=(2.08, 28.0),
        arrowprops=dict(arrowstyle="<->", color=ORANGE, lw=1.6),
    )
    ax.text(
        1.98,
        46.0,
        "+39.0 pp",
        ha="right",
        va="center",
        fontsize=8.5,
        fontweight="bold",
        color="white",
        bbox=dict(boxstyle="round,pad=0.25", facecolor=ORANGE, edgecolor="none"),
        zorder=6,
    )

    q_row = df[(df["n_orders"] == 20) & (df["policy"] == "Tabular Q-Learning")]
    if not q_row.empty:
        q_val = float(q_row.iloc[0]["fresh_on_time_pct_mean"])
        ax.scatter([0], [q_val], marker="D", s=66, color=TEAL, edgecolor="white", linewidth=1.2, zorder=6, label="Tabular Q-Learning")
        ax.annotate(
            f"{q_val:.2f}% (Q-Table)",
            (0, q_val),
            xytext=(8, 6),
            textcoords="offset points",
            ha="left",
            fontsize=8.6,
            fontweight="bold",
            color=TEAL,
        )

    ax.set_xticks(x_pos)
    ax.set_xticklabels(["20 Orders", "100 Orders", "500 Orders"], fontsize=9.6, fontweight="bold", color="#1E293B")
    ax.set_xlim(-0.22, 2.26)
    ax.set_ylim(0, 108)
    ax.set_yticks([0, 50, 100])
    ax.set_yticklabels(["0%", "50%", "100%"], fontsize=9, color="#475569")
    ax.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.set_title("B. SCALING 20 → 500 ORDERS (30 SEEDS)", loc="left", fontsize=9.4, fontweight="bold", color="#334155", pad=12)
    ax.legend(loc="lower left", frameon=True, facecolor="white", framealpha=0.94, edgecolor="#E2E8F0", ncol=2, fontsize=7.6)
    fig.tight_layout()
    fig.savefig(out_scale, dpi=260)
    plt.close(fig)


def _simulate_behavior_stats(policy, seed: int, regime: str):
    env = FoodRescueEnv(n_orders=100, n_drivers=20, k=5, regime=regime, seed=seed)
    obs, _ = env.reset(seed=seed)
    done = False
    fresh_acts = [0, 0, 0]
    nonfresh_acts = [0, 0, 0]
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
    return env, fresh_acts, nonfresh_acts


def _make_slide12_behavior_chart(out_path: str) -> None:
    dqn = DQNAgent.load("checkpoints/dqn_100.pt")
    nearest = get_baseline_policy("nearest", seed=1000)

    seeds = list(range(1000, 1030))
    bins = np.arange(480, 1081, 30)
    arr_counts = np.zeros(len(bins) - 1)
    spoil_near = np.zeros(len(bins) - 1)
    spoil_dqn = np.zeros(len(bins) - 1)

    for s in seeds:
        env_n, _, _ = _simulate_behavior_stats(nearest, seed=s, regime="mixed")
        env_d, _, _ = _simulate_behavior_stats(dqn, seed=s, regime="mixed")
        arr_counts += np.histogram([r.order.arrival_time for r in env_n.order_records], bins=bins)[0]
        sn_t = [r.order.deadline - r.order.trip_minutes for r in env_n.order_records if r.order.perishable and r.status != "delivered"]
        sd_t = [r.order.deadline - r.order.trip_minutes for r in env_d.order_records if r.order.perishable and r.status != "delivered"]
        spoil_near += np.histogram(sn_t, bins=bins)[0]
        spoil_dqn += np.histogram(sd_t, bins=bins)[0]

    arr_counts /= len(seeds)
    cum_near = np.cumsum(spoil_near) / len(seeds)
    cum_dqn = np.cumsum(spoil_dqn) / len(seeds)

    act_rows = []
    for reg_label, reg in [("Quiet", "quiet"), ("Busy", "busy")]:
        nf_tot = np.zeros(3)
        fr_tot = np.zeros(3)
        for s in seeds:
            _, fr, nf = _simulate_behavior_stats(dqn, seed=s, regime=reg)
            nf_tot += np.array(nf)
            fr_tot += np.array(fr)
        act_rows.append((f"{reg_label} · Fresh", 100.0 * fr_tot / max(1.0, fr_tot.sum())))
        act_rows.append((f"{reg_label} · Non-Fresh", 100.0 * nf_tot / max(1.0, nf_tot.sum())))

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.0, 4.15), dpi=260)
    fig.patch.set_facecolor("white")

    # Left panel: Rush-hour arrivals & cumulative fresh spoilage (legend ABOVE plot — zero bar overlap!)
    bin_centers = (bins[:-1] + bins[1:]) / 2.0
    ax1.bar(bin_centers, arr_counts, width=23, color="#CBD5E1", alpha=0.72, label="Arrivals / 30m", zorder=1)
    ax1_r = ax1.twinx()
    ax1_r.plot(bin_centers, cum_near, marker="o", markersize=4.5, linewidth=2.4, color=NAVY, label="Spoiled (Nearest)", zorder=3)
    ax1_r.plot(bin_centers, cum_dqn, marker="s", markersize=4.5, linewidth=2.6, color=ORANGE, label="Spoiled (DQN)", zorder=4)

    # -73% fresh spoilage reduction badge cleanly in open right space (zero curve touch!)
    pct_drop = round(100.0 * (1.0 - cum_dqn[-1] / max(0.01, cum_near[-1])))
    ax1_r.annotate(
        "",
        xy=(1072, cum_dqn[-1] + 0.25),
        xytext=(1072, cum_near[-1] - 0.25),
        arrowprops=dict(arrowstyle="<->", color=ORANGE, lw=1.7),
    )
    ax1_r.text(
        1060,
        cum_dqn[-1] + (cum_near[-1] - cum_dqn[-1]) * 0.42,
        f"−{pct_drop}% spoiled",
        ha="right",
        va="center",
        fontsize=8.6,
        fontweight="bold",
        color="white",
        bbox=dict(boxstyle="round,pad=0.28", facecolor=ORANGE, edgecolor="none"),
        zorder=5,
    )

    x_ticks = [480, 600, 720, 840, 960, 1080]
    ax1.set_xticks(x_ticks)
    ax1.set_xticklabels([f"{h // 60:02d}:00" for h in x_ticks], fontsize=8.8, color="#334155")
    ax1.set_xlabel("Time of Day", fontsize=9.2, fontweight="bold", color="#334155")
    ax1.set_ylabel("Arrivals / 30 min", fontsize=9.0, color="#64748B")
    ax1_r.set_ylabel("Cum. Spoiled Fresh", fontsize=9.0, fontweight="bold", color="#1E293B")
    ax1.set_title("A. RUSH-HOUR SPIKES & SPOILAGE (30 SEEDS)", loc="left", fontsize=9.3, fontweight="bold", color="#334155", pad=30)
    ax1.spines["top"].set_visible(False)
    ax1_r.spines["top"].set_visible(False)
    ax1.grid(axis="y", linestyle="--", alpha=0.3)

    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1_r.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", bbox_to_anchor=(-0.02, 1.12), ncol=3, frameon=False, fontsize=8.0, columnspacing=0.9)

    # Right panel: Action mix
    y_labels = [r[0] for r in act_rows]
    slot0 = np.array([r[1][0] for r in act_rows])
    alt = np.array([r[1][1] for r in act_rows])
    defer = np.array([r[1][2] for r in act_rows])
    y = np.arange(len(y_labels))

    ax2.barh(y, slot0, height=0.62, color=NAVY, label="Closest (Slot 0)")
    ax2.barh(y, alt, left=slot0, height=0.62, color=TEAL, label="Alt Driver")
    ax2.barh(y, defer, left=slot0 + alt, height=0.62, color=GOLD, label="Hold 10m (Defer)")
    for yi, (s0, al, df_v) in enumerate(zip(slot0, alt, defer)):
        if s0 >= 12:
            ax2.text(s0 / 2, yi, f"{s0:.0f}%", va="center", ha="center", color="white", fontsize=8.8, fontweight="bold")
        if al >= 9:
            ax2.text(s0 + al / 2, yi, f"{al:.0f}%", va="center", ha="center", color="white", fontsize=8.4, fontweight="bold")
        if df_v >= 10:
            ax2.text(s0 + al + df_v / 2, yi, f"{df_v:.0f}%", va="center", ha="center", color="#1E293B", fontsize=8.8, fontweight="bold")

    ax2.set_yticks(y)
    ax2.set_yticklabels(y_labels, fontsize=9.2, fontweight="bold", color="#1E293B")
    ax2.set_xlim(0, 100)
    ax2.set_xticks([0, 25, 50, 75, 100])
    ax2.set_xticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=8.8, color="#475569")
    ax2.set_xlabel("Action Share (%)", fontsize=9.2, fontweight="bold", color="#334155")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.spines["left"].set_color("#CBD5E1")
    ax2.spines["bottom"].set_color("#CBD5E1")
    ax2.set_title("B. WHAT DQN LEARNED: STRATEGIC DEFERRAL", loc="left", fontsize=9.3, fontweight="bold", color="#334155", pad=30)
    ax2.legend(loc="upper center", bbox_to_anchor=(0.48, 1.12), ncol=3, frameon=False, fontsize=8.2)

    fig.tight_layout()
    fig.savefig(out_path, dpi=260)
    plt.close(fig)


def _add_callout(slide, left, top, width, height, bold_prefix: str, rest: str, fill_rgb: RGBColor, border_rgb: RGBColor, prefix_rgb: RGBColor = RGBColor(27, 54, 93)) -> None:
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    box.fill.solid()
    box.fill.fore_color.rgb = fill_rgb
    box.line.color.rgb = border_rgb
    box.line.width = Pt(1.1)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.18)
    tf.margin_right = Inches(0.18)
    tf.margin_top = Inches(0.11)
    p = tf.paragraphs[0]
    r1 = p.add_run()
    r1.text = bold_prefix
    r1.font.name = "IBM Plex Sans"
    r1.font.bold = True
    r1.font.size = Pt(11.8)
    r1.font.color.rgb = prefix_rgb
    r2 = p.add_run()
    r2.text = rest
    r2.font.name = "IBM Plex Sans"
    r2.font.size = Pt(11.8)
    r2.font.color.rgb = RGBColor(51, 65, 85)


def _add_kpi_card(slide, left, top, width, height, big_num: str, label: str, sub: str, accent_rgb: RGBColor, dark: bool = False) -> None:
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    box.fill.solid()
    box.fill.fore_color.rgb = RGBColor(30, 41, 59) if dark else RGBColor(248, 250, 252)
    box.line.color.rgb = RGBColor(51, 65, 85) if dark else RGBColor(226, 232, 240)
    box.line.width = Pt(1.0)

    # Top accent strip
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left + 0.14), Inches(top + 0.08), Inches(0.45), Inches(0.045))
    bar.fill.solid()
    bar.fill.fore_color.rgb = accent_rgb
    bar.line.fill.background()

    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.16)
    tf.margin_right = Inches(0.14)
    tf.margin_top = Inches(0.15)
    tf.margin_bottom = Inches(0.08)

    p0 = tf.paragraphs[0]
    r0 = p0.add_run()
    r0.text = big_num
    r0.font.name = "IBM Plex Mono"
    r0.font.size = Pt(21.0 if dark else 18.0)
    r0.font.bold = True
    r0.font.color.rgb = accent_rgb

    p1 = tf.add_paragraph()
    p1.space_before = Pt(2)
    r1 = p1.add_run()
    r1.text = label
    r1.font.name = "IBM Plex Sans"
    r1.font.size = Pt(10.8 if dark else 10.2)
    r1.font.bold = True
    r1.font.color.rgb = RGBColor(248, 250, 252) if dark else RGBColor(15, 23, 42)

    if sub:
        p2 = tf.add_paragraph()
        p2.space_before = Pt(1)
        r2 = p2.add_run()
        r2.text = sub
        r2.font.name = "IBM Plex Sans"
        r2.font.size = Pt(9.2)
        r2.font.color.rgb = RGBColor(148, 163, 184) if dark else RGBColor(100, 116, 139)


def _set_textbox_body(shape, new_text: str) -> None:
    tf = shape.text_frame
    if tf.paragraphs:
        p = tf.paragraphs[0]
        if p.runs:
            p.runs[0].text = new_text
            for r in p.runs[1:]:
                r.text = ""
        else:
            p.text = new_text


def _add_light_header(slide, tag: str, title: str) -> None:
    bg = slide.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = RGBColor(255, 255, 255)

    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.67), Inches(1.37), Inches(12.0), Inches(0.015))
    line.fill.solid()
    line.fill.fore_color.rgb = RGBColor(226, 232, 240)
    line.line.fill.background()

    tb_tag = slide.shapes.add_textbox(Inches(0.67), Inches(0.46), Inches(12.0), Inches(0.24))
    r_tag = tb_tag.text_frame.paragraphs[0].add_run()
    r_tag.text = tag
    r_tag.font.name = "IBM Plex Mono"
    r_tag.font.size = Pt(10.5)
    r_tag.font.bold = True
    r_tag.font.color.rgb = RGBColor(194, 65, 12)

    tb_title = slide.shapes.add_textbox(Inches(0.67), Inches(0.78), Inches(12.0), Inches(0.42))
    r_title = tb_title.text_frame.paragraphs[0].add_run()
    r_title.text = title
    r_title.font.name = "IBM Plex Sans"
    r_title.font.size = Pt(24.0)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(15, 23, 42)


def _add_slide_footer(slide, slide_num: int, total_slides: int) -> None:
    # Remove any prior footer shapes we added (at bottom >= 7.05")
    for sh in list(slide.shapes):
        if sh.top >= Inches(7.05):
            sh._element.getparent().remove(sh._element)

    rule = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.67), Inches(7.10), Inches(12.0), Inches(0.01))
    rule.fill.solid()
    rule.fill.fore_color.rgb = RGBColor(226, 232, 240)
    rule.line.fill.background()

    tb_left = slide.shapes.add_textbox(Inches(0.67), Inches(7.14), Inches(8.0), Inches(0.24))
    rl = tb_left.text_frame.paragraphs[0].add_run()
    rl.text = "Learning to Dispatch Rescued Food · KBTU Artificial Intelligence Defense"
    rl.font.name = "IBM Plex Mono"
    rl.font.size = Pt(8.5)
    rl.font.color.rgb = RGBColor(148, 163, 184)

    tb_right = slide.shapes.add_textbox(Inches(10.67), Inches(7.14), Inches(2.0), Inches(0.24))
    pr = tb_right.text_frame.paragraphs[0]
    pr.alignment = PP_ALIGN.RIGHT
    rr = pr.add_run()
    rr.text = f"{slide_num:02d} / {total_slides:02d}"
    rr.font.name = "IBM Plex Mono"
    rr.font.size = Pt(8.8)
    rr.font.bold = True
    rr.font.color.rgb = RGBColor(100, 116, 139)


def _find_slide_by_title(prs: Presentation, substring: str) -> int | None:
    for idx, slide in enumerate(prs.slides):
        for sh in slide.shapes:
            if sh.has_text_frame and substring in sh.text_frame.text:
                return idx
    return None


def _rebuild_slide13_critique(slide) -> None:
    for sh in list(slide.shapes):
        sh._element.getparent().remove(sh._element)

    _add_light_header(slide, "6 · CRITICAL REFLECTION", "Honest Flaws, Trade-Offs & Limitations")

    cards = [
        (
            "01 · FRESH VS. NON-FRESH TRADE-OFF",
            RGBColor(200, 75, 19),
            "Deferring non-fresh boxes boosts fresh rescue by +36.2 pp, but slightly raises total waste on 100 orders (32.0 vs. 30.9 u).",
            "Next step: dynamic deadline-aware deferral cap.",
        ),
        (
            "02 · COARSE TABULAR STATE SPACE",
            RGBColor(15, 118, 110),
            "192-state Q-Learning hits 85.8% fresh on 20 orders, but wastes 8.6 vs. 5.5 units due to coarse state bins.",
            "Solved at scale by continuous Pair-Scoring DQN.",
        ),
        (
            "03 · SINGLE-ORDER DISPATCH GAP",
            RGBColor(27, 54, 93),
            "DQN (87.2%) still trails offline CP-SAT (96.2%) because it assigns one order at a time without multi-stop batching.",
            "Next step: route-batching or lookahead rollout.",
        ),
        (
            "04 · SIMULATOR ASSUMPTIONS",
            RGBColor(100, 116, 139),
            "Synthetic rush peaks and flat 10% volunteer rejections simplify real Pittsburgh traffic and individual driver habits.",
            "Next step: train on real historical acceptance logs.",
        ),
    ]

    coords = [(0.67, 1.75), (6.80, 1.75), (0.67, 4.35), (6.80, 4.35)]
    for (left, top), (title, accent, body, next_step) in zip(coords, cards):
        card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(5.86), Inches(2.28))
        card.fill.solid()
        card.fill.fore_color.rgb = RGBColor(248, 250, 252)
        card.line.color.rgb = RGBColor(226, 232, 240)
        card.line.width = Pt(1.0)

        strip = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left + 0.22), Inches(top + 0.20), Inches(0.50), Inches(0.05))
        strip.fill.solid()
        strip.fill.fore_color.rgb = accent
        strip.line.fill.background()

        tf = card.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.22)
        tf.margin_right = Inches(0.22)
        tf.margin_top = Inches(0.36)

        p0 = tf.paragraphs[0]
        r0 = p0.add_run()
        r0.text = title
        r0.font.name = "IBM Plex Mono"
        r0.font.size = Pt(10.5)
        r0.font.bold = True
        r0.font.color.rgb = accent

        p1 = tf.add_paragraph()
        p1.space_before = Pt(8)
        r1 = p1.add_run()
        r1.text = body
        r1.font.name = "IBM Plex Sans"
        r1.font.size = Pt(13.0)
        r1.font.color.rgb = RGBColor(30, 41, 59)

        p2 = tf.add_paragraph()
        p2.space_before = Pt(10)
        r2 = p2.add_run()
        r2.text = "→ " + next_step
        r2.font.name = "IBM Plex Sans"
        r2.font.size = Pt(11.0)
        r2.font.bold = True
        r2.font.color.rgb = RGBColor(100, 116, 139)


def _rebuild_slide14_ethics(slide) -> None:
    for sh in list(slide.shapes):
        sh._element.getparent().remove(sh._element)

    _add_light_header(slide, "ETHICS & SAFETY (LO7)", "Fairness & Burnout Guardrails in Volunteer Logistics")

    # Left column: Risks
    lbl_l = slide.shapes.add_textbox(Inches(0.67), Inches(1.68), Inches(5.6), Inches(0.26))
    rl = lbl_l.text_frame.paragraphs[0].add_run()
    rl.text = "REAL-WORLD RISKS"
    rl.font.name = "IBM Plex Mono"
    rl.font.size = Pt(10.5)
    rl.font.bold = True
    rl.font.color.rgb = RGBColor(194, 65, 12)

    risks = [
        ("Shelter Starvation", "Distance penalties (−0.05/km) can deprioritize distant, underserved neighborhoods."),
        ("Volunteer Burnout", "Learned policies can repeatedly overload reliable drivers while leaving others idle."),
    ]
    for idx, (r_title, r_body) in enumerate(risks):
        top = 2.08 + idx * 1.66
        card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.67), Inches(top), Inches(5.68), Inches(1.42))
        card.fill.solid()
        card.fill.fore_color.rgb = RGBColor(254, 245, 238)
        card.line.color.rgb = RGBColor(242, 212, 192)
        card.line.width = Pt(1.0)
        tf = card.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.20)
        tf.margin_right = Inches(0.20)
        tf.margin_top = Inches(0.18)
        p0 = tf.paragraphs[0]
        t0 = p0.add_run()
        t0.text = r_title
        t0.font.name = "IBM Plex Sans"
        t0.font.size = Pt(14.5)
        t0.font.bold = True
        t0.font.color.rgb = RGBColor(15, 23, 42)
        p1 = tf.add_paragraph()
        p1.space_before = Pt(5)
        t1 = p1.add_run()
        t1.text = r_body
        t1.font.name = "IBM Plex Sans"
        t1.font.size = Pt(12.2)
        t1.font.color.rgb = RGBColor(51, 65, 85)

    # Right column: Safeguards
    lbl_r = slide.shapes.add_textbox(Inches(6.85), Inches(1.68), Inches(5.8), Inches(0.26))
    rr = lbl_r.text_frame.paragraphs[0].add_run()
    rr.text = "SAFEGUARDS & HUMAN OVERSIGHT"
    rr.font.name = "IBM Plex Mono"
    rr.font.size = Pt(10.5)
    rr.font.bold = True
    rr.font.color.rgb = RGBColor(15, 118, 110)

    panel_r = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(6.85), Inches(2.08), Inches(5.82), Inches(3.08))
    panel_r.fill.solid()
    panel_r.fill.fore_color.rgb = RGBColor(248, 250, 252)
    panel_r.line.color.rgb = RGBColor(226, 232, 240)
    panel_r.line.width = Pt(1.0)

    safeguards = [
        ("01", "Neighborhood Quotas", "Guarantee minimum weekly rescues for distant shelters."),
        ("02", "Driver Dispatch Caps", "Hard trip cap per shift + live Gini workload monitoring."),
        ("03", "Human-in-the-Loop XAI", "Coordinators see Q-values & can override any AI suggestion."),
    ]
    for idx, (num, s_title, s_desc) in enumerate(safeguards):
        y = 2.28 + idx * 0.94
        badge = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.08), Inches(y + 0.04), Inches(0.46), Inches(0.36))
        badge.fill.solid()
        badge.fill.fore_color.rgb = RGBColor(15, 118, 110)
        badge.line.fill.background()
        pb = badge.text_frame.paragraphs[0]
        pb.alignment = PP_ALIGN.CENTER
        rb = pb.add_run()
        rb.text = num
        rb.font.name = "IBM Plex Mono"
        rb.font.size = Pt(10.5)
        rb.font.bold = True
        rb.font.color.rgb = RGBColor(255, 255, 255)

        tb = slide.shapes.add_textbox(Inches(7.68), Inches(y), Inches(4.80), Inches(0.76))
        tf = tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        a0 = p0.add_run()
        a0.text = s_title
        a0.font.name = "IBM Plex Sans"
        a0.font.size = Pt(12.8)
        a0.font.bold = True
        a0.font.color.rgb = RGBColor(15, 23, 42)
        p1 = tf.add_paragraph()
        p1.space_before = Pt(2)
        a1 = p1.add_run()
        a1.text = s_desc
        a1.font.name = "IBM Plex Sans"
        a1.font.size = Pt(11.2)
        a1.font.color.rgb = RGBColor(71, 85, 105)

    # Bottom Empirical Proof Banner (implemented & verified!)
    _add_callout(
        slide,
        0.67,
        5.56,
        12.0,
        1.18,
        "Implemented & Verified Live (Fairness Cap): ",
        "Capping volunteer drivers at ≤5 trips/day lowers Gini workload inequality from 0.30 → 0.25 and cuts total waste (59 → 52 units) with zero drop in fresh food rescued (82.3%) — toggleable live in our Command Center.",
        RGBColor(240, 253, 250),
        RGBColor(153, 246, 228),
        prefix_rgb=RGBColor(15, 118, 110),
    )


def _rebuild_demo_slide(slide, dashboard_img: str) -> None:
    for sh in list(slide.shapes):
        sh._element.getparent().remove(sh._element)

    bg = slide.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = RGBColor(15, 23, 42)

    tb_tag = slide.shapes.add_textbox(Inches(0.67), Inches(0.38), Inches(12.0), Inches(0.24))
    r_tag = tb_tag.text_frame.paragraphs[0].add_run()
    r_tag.text = "LIVE INTERACTIVE DEMO & REPRODUCIBLE CODE"
    r_tag.font.name = "IBM Plex Mono"
    r_tag.font.size = Pt(10.5)
    r_tag.font.bold = True
    r_tag.font.color.rgb = RGBColor(251, 146, 60)

    tb_title = slide.shapes.add_textbox(Inches(0.67), Inches(0.68), Inches(12.0), Inches(0.46))
    r_title = tb_title.text_frame.paragraphs[0].add_run()
    r_title.text = "FoodRescue AI Command Center & Live Lab"
    r_title.font.name = "IBM Plex Sans"
    r_title.font.size = Pt(25.0)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(248, 250, 252)

    div = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.67), Inches(1.24), Inches(12.0), Inches(0.015))
    div.fill.solid()
    div.fill.fore_color.rgb = RGBColor(51, 65, 85)
    div.line.fill.background()

    # Left Column: Compact 4-step live showcase cards + launch commands
    steps = [
        ("01", RGBColor(251, 146, 60), "Split-Screen Pittsburgh Map", "Real OSRM roads · Live 82.3% vs 47.1% scoreboard & ★ AI SAVE pins."),
        ("02", RGBColor(167, 139, 250), "Beat-the-AI Quiz (C) & What-If XAI", "Test your call vs DQN · Flip Fresh ↔ Non-fresh live on PyTorch."),
        ("03", RGBColor(45, 212, 191), "AI Lab: 7-Model Arena & 4s Trainer (L)", "Run all policies + CP-SAT on any seed · Train a new DQN live in 4s."),
        ("04", RGBColor(96, 165, 250), "Fairness Cap & Ablation Duel", "1-click Ablation Duel (DQN vs No-Spoil) & Gini burnout cap ≤5/drv."),
    ]
    for idx, (num, accent, heading, desc) in enumerate(steps):
        y = 1.48 + idx * 1.04
        card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.67), Inches(y), Inches(4.56), Inches(0.92))
        card.fill.solid()
        card.fill.fore_color.rgb = RGBColor(24, 34, 52)
        card.line.color.rgb = RGBColor(51, 65, 85)
        card.line.width = Pt(1.0)

        pill = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.82), Inches(y + 0.16), Inches(0.42), Inches(0.32))
        pill.fill.solid()
        pill.fill.fore_color.rgb = accent
        pill.line.fill.background()
        pp = pill.text_frame.paragraphs[0]
        pp.alignment = PP_ALIGN.CENTER
        rp = pp.add_run()
        rp.text = num
        rp.font.name = "IBM Plex Mono"
        rp.font.size = Pt(9.8)
        rp.font.bold = True
        rp.font.color.rgb = RGBColor(15, 23, 42)

        tb = slide.shapes.add_textbox(Inches(1.36), Inches(y + 0.10), Inches(3.74), Inches(0.76))
        tf = tb.text_frame
        tf.word_wrap = True
        p0 = tf.paragraphs[0]
        r0 = p0.add_run()
        r0.text = heading
        r0.font.name = "IBM Plex Sans"
        r0.font.size = Pt(11.8)
        r0.font.bold = True
        r0.font.color.rgb = RGBColor(248, 250, 252)
        p1 = tf.add_paragraph()
        p1.space_before = Pt(2)
        r1 = p1.add_run()
        r1.text = desc
        r1.font.name = "IBM Plex Sans"
        r1.font.size = Pt(9.8)
        r1.font.color.rgb = RGBColor(148, 163, 184)

    # Compact CLI box at bottom left
    card_cli = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.67), Inches(5.72), Inches(4.56), Inches(1.02))
    card_cli.fill.solid()
    card_cli.fill.fore_color.rgb = RGBColor(10, 17, 28)
    card_cli.line.color.rgb = RGBColor(71, 85, 105)
    card_cli.line.width = Pt(1.0)
    tf_c = card_cli.text_frame
    tf_c.word_wrap = True
    tf_c.margin_left = Inches(0.16)
    tf_c.margin_top = Inches(0.12)
    pc0 = tf_c.paragraphs[0]
    rc0 = pc0.add_run()
    rc0.text = "RUN LIVE WEB OR CLI (<2s)"
    rc0.font.name = "IBM Plex Mono"
    rc0.font.size = Pt(8.8)
    rc0.font.bold = True
    rc0.font.color.rgb = RGBColor(45, 212, 191)
    pc1 = tf_c.add_paragraph()
    pc1.space_before = Pt(4)
    rc1 = pc1.add_run()
    rc1.text = "$ python frontend/server.py  → :8080\n$ python run_demo.py --policy dqn --orders 100"
    rc1.font.name = "IBM Plex Mono"
    rc1.font.size = Pt(9.5)
    rc1.font.color.rgb = RGBColor(253, 186, 116)

    # Right Column: Crisp Framed Screenshot of New Simplified Command Center
    if os.path.exists(dashboard_img):
        frame = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(5.46), Inches(1.48), Inches(7.22), Inches(4.78))
        frame.fill.solid()
        frame.fill.fore_color.rgb = RGBColor(7, 13, 11)
        frame.line.color.rgb = RGBColor(71, 85, 105)
        frame.line.width = Pt(1.5)

        slide.shapes.add_picture(dashboard_img, Inches(5.54), Inches(1.56), width=Inches(7.06))

        cap = slide.shapes.add_textbox(Inches(5.46), Inches(6.34), Inches(7.22), Inches(0.42))
        cap.text_frame.word_wrap = True
        pc = cap.text_frame.paragraphs[0]
        pc.alignment = PP_ALIGN.CENTER
        rc = pc.add_run()
        rc.text = "Live Command Center · Busy Rush (Seed 1002): DQN 82.3% vs. Nearest 47.1% (+35.3%) · 15 / 15"
        rc.font.name = "IBM Plex Mono"
        rc.font.size = Pt(8.8)
        rc.font.color.rgb = RGBColor(148, 163, 184)

    foot = slide.shapes.add_textbox(Inches(0.67), Inches(6.98), Inches(12.0), Inches(0.28))
    foot.text_frame.word_wrap = True
    pf = foot.text_frame.paragraphs[0]
    pf.alignment = PP_ALIGN.CENTER
    rf = pf.add_run()
    rf.text = "Sultan Sakyp · Nurkin Aidar · Zhashkeyev Aikhan — Ready for Live Testing & Q&A"
    rf.font.name = "IBM Plex Mono"
    rf.font.size = Pt(10.0)
    rf.font.color.rgb = RGBColor(148, 163, 184)


def patch_presentation(pptx_path: str) -> None:
    os.makedirs("results/charts", exist_ok=True)
    s9_img = "results/charts/slide9_table_exact.png"
    s10_img = "results/charts/slide10_regime_exact.png"
    s11_abl = "results/charts/slide11_ablation_exact.png"
    s11_scl = "results/charts/slide11_scaling_exact.png"
    s12_beh = "results/charts/slide12_behavior_exact.png"
    dash_img = "results/charts/web_dashboard_demo.png"

    _make_slide9_chart(s9_img)
    _make_slide10_chart(s10_img)
    _make_slide11_charts(s11_abl, s11_scl)
    _make_slide12_behavior_chart(s12_beh)

    prs = Presentation(pptx_path)

    # --- Slide 1 (Cover): Add 3 Dark-Glass Executive Headline KPI Cards ---
    s1 = prs.slides[0]
    for sh in list(s1.shapes):
        if Inches(4.4) <= sh.top <= Inches(5.95):
            sh._element.getparent().remove(sh._element)
    _add_kpi_card(s1, 0.75, 4.52, 3.70, 1.24, "+36.2 pp", "Fresh Food Rescued", "87.2% vs. 51.0% (30 seeds)", RGBColor(251, 146, 60), dark=True)
    _add_kpi_card(s1, 4.81, 4.52, 3.70, 1.24, "+43.1 pp", "Rush-Hour Survival", "82.8% vs. 39.7% under spikes", RGBColor(45, 212, 191), dark=True)
    _add_kpi_card(s1, 8.88, 4.52, 3.70, 1.24, "20 → 500", "Dynamic Scale + Live XAI", "Fixed k+1 MDP · Live Trainer", RGBColor(96, 165, 250), dark=True)

    # --- Slide 2 (Team & Ownership): Align all 3 module cards symmetrically + fix wrap ---
    s2 = prs.slides[1]
    for idx in (2, 3, 4):
        s2.shapes[idx].top = Inches(2.22)
        s2.shapes[idx].height = Inches(3.64)
    dy1 = Inches(2.48) - s2.shapes[9].top
    for idx in (9, 10, 15, 16, 17, 18, 19, 20):
        s2.shapes[idx].top += dy1
    dy23 = Inches(2.48) - s2.shapes[11].top
    for idx in (11, 12, 13, 14, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32):
        s2.shapes[idx].top += dy23
    for arrow_idx in (5, 6):
        s2.shapes[arrow_idx].top = Inches(3.92)
    # Enable wrapping & clean height on Card 2's 2nd bullet so it never overflows the card!
    s2.shapes[24].text_frame.word_wrap = True
    s2.shapes[24].width = Inches(2.92)
    s2.shapes[24].height = Inches(0.56)
    _set_textbox_body(s2.shapes[24], "192-state Q-table & Live XAI / AI Lab UI")
    # Shift Card 2's 3rd bullet down neatly to align with Card 1's 3rd bullet
    s2.shapes[25].top = Inches(4.91)
    s2.shapes[26].top = Inches(4.91)

    for sh in list(s2.shapes):
        if "AUTO_SHAPE" in str(sh.shape_type) and sh.top > Inches(5.95):
            sh._element.getparent().remove(sh._element)
    _add_callout(
        s2,
        0.67,
        6.08,
        12.0,
        0.82,
        "Integrated Live Command Center & AI Lab: ",
        "Split-screen Pittsburgh OSRM map · Counterfactual What-If PyTorch XAI · Beat-the-AI Quiz · 7-Model Arena · 4s Live Trainer & Fairness Burnout Cap.",
        RGBColor(244, 246, 249),
        RGBColor(215, 222, 232),
    )

    # --- Slide 4: Shorter, Punchier Research Claim ---
    s4 = prs.slides[3]
    _set_textbox_body(
        s4.shapes[11],
        "A fixed k+1 Pair-Scoring MDP lets RL scale from 20 to 500 orders — learning to hold non-urgent donations so fresh food reaches shelters before spoilage.",
    )
    _set_textbox_body(
        s4.shapes[14],
        "FCFS & Nearest only optimize now — taking a non-fresh box leaves a fresh burst unserved 10 min later.",
    )

    # --- Slide 6: Scannable MDP Specs ---
    s6 = prs.slides[5]
    _set_textbox_body(
        s6.shapes[9],
        "6D global state (time, rush, waiting fresh, free %, fresh, slack) + 6D pair features for k=5 closest feasible drivers.",
    )
    _set_textbox_body(
        s6.shapes[11],
        "Slots 0..4 assign to i-th closest feasible driver (capacity, shift, deadline); slot 5 holds order 10 min (non-blocking).",
    )
    _set_textbox_body(
        s6.shapes[13],
        "+1/unit (+2 fresh bonus) · −15 fresh spoiled (−2 non-fresh) · −0.05/km · −0.05 hold.",
    )
    _set_textbox_body(
        s6.shapes[15],
        "Driver moves to drop-off and stays busy until delivery; 10% offer declines trigger a 5-min cooldown.",
    )

    # --- Slide 7: Scaling Progression ---
    s7 = prs.slides[6]
    _set_textbox_body(
        s7.shapes[21],
        "Q-Learning (20 ord) → Pair-Scoring DQN (100 ord) → Warm-Start Transfer (500 ord).",
    )

    # --- Slide 9: 3-KPI Headline Strip + Tighter 5-Metric Table ---
    s9 = prs.slides[8]
    for sh in list(s9.shapes):
        if "PICTURE" in str(sh.shape_type) or ("AUTO_SHAPE" in str(sh.shape_type) and sh.top > Inches(1.42) and sh.top < Inches(7.0)):
            sh._element.getparent().remove(sh._element)
    _add_kpi_card(s9, 0.67, 1.48, 3.80, 1.04, "+36.2 pp", "Fresh On-Time vs. Nearest", "87.19% vs. 50.99% (30 seeds)", RGBColor(200, 75, 19))
    _add_kpi_card(s9, 4.77, 1.48, 3.80, 1.04, "−2.6 min", "Faster Average Delivery", "61.5 m vs. 64.1 m", RGBColor(15, 118, 110))
    _add_kpi_card(s9, 8.87, 1.48, 3.80, 1.04, "−0.57 km/u", "Less Distance per Unit", "9.87 vs. 10.44 km/unit", RGBColor(27, 54, 93))
    s9.shapes.add_picture(s9_img, Inches(0.67), Inches(2.66), width=Inches(12.0))

    # --- Slide 10: Regimes (Clean Badges + Punchier Callouts) ---
    s10 = prs.slides[9]
    for sh in list(s10.shapes):
        if "PICTURE" in str(sh.shape_type) or ("AUTO_SHAPE" in str(sh.shape_type) and sh.top > Inches(4.0) and sh.top < Inches(7.0)):
            sh._element.getparent().remove(sh._element)
    s10.shapes.add_picture(s10_img, Inches(0.72), Inches(1.50), width=Inches(11.88))
    _add_callout(
        s10,
        0.72,
        5.90,
        5.74,
        0.98,
        "Quiet Hours: ",
        "DQN reaches 91.2% vs. Nearest 75.2% (+16.0 pp), approaching offline CP-SAT (99.3%).",
        RGBColor(244, 246, 249),
        RGBColor(215, 222, 232),
    )
    _add_callout(
        s10,
        6.86,
        5.90,
        5.74,
        0.98,
        "Busy Rush Hours: ",
        "Nearest collapses to 39.7% while DQN holds 82.8% (+43.1 pp) — with lower waste (47.4 vs. 51.1 u) & smaller CP-SAT gap.",
        RGBColor(254, 245, 238),
        RGBColor(242, 212, 192),
    )

    # --- Slide 11: Ablation Drop Pills + Scaling +39 pp ---
    s11 = prs.slides[10]
    for sh in list(s11.shapes):
        if "PICTURE" in str(sh.shape_type) or ("AUTO_SHAPE" in str(sh.shape_type) and sh.top > Inches(4.0) and sh.top < Inches(7.0)):
            sh._element.getparent().remove(sh._element)
    s11.shapes.add_picture(s11_abl, Inches(0.65), Inches(1.58), width=Inches(5.88))
    s11.shapes.add_picture(s11_scl, Inches(6.80), Inches(1.58), width=Inches(5.88))
    _add_callout(
        s11,
        0.65,
        5.76,
        5.88,
        1.08,
        "Ablation Proof: ",
        "Removing freshness drops DQN −17.0 pp; removing spoilage penalty drops it −29.5 pp (deferral falls 66.5% → 33.1%).",
        RGBColor(244, 246, 249),
        RGBColor(215, 222, 232),
    )
    _add_callout(
        s11,
        6.80,
        5.76,
        5.88,
        1.08,
        "Scaling (20 → 500): ",
        "Q-Learning hits 85.8% at 20 orders; warm-started DQN holds 65.4% at 500 vs. Nearest 26.4% (+39.0 pp) with lower waste.",
        RGBColor(254, 245, 238),
        RGBColor(242, 212, 192),
    )

    # --- Slide 12: What DQN Learned (Zero Legend Overlap + -73% Spoilage Badge) ---
    beh_idx = _find_slide_by_title(prs, "What DQN Learned")
    if beh_idx is not None:
        s12_new = prs.slides[beh_idx]
        for sh in list(s12_new.shapes):
            sh._element.getparent().remove(sh._element)
    else:
        blank_layout = prs.slide_layouts[-1]
        s12_new = prs.slides.add_slide(blank_layout)
        sldIdLst = prs.slides._sldIdLst
        new_id = sldIdLst[-1]
        sldIdLst.remove(new_id)
        sldIdLst.insert(11, new_id)

    _add_light_header(s12_new, "6 · RESULTS · EXPLAINABILITY", "What DQN Learned: Rush-Hour Mechanics & Strategic Deferral")
    s12_new.shapes.add_picture(s12_beh, Inches(0.67), Inches(1.52), width=Inches(12.0))
    _add_callout(
        s12_new,
        0.67,
        5.88,
        5.82,
        1.02,
        "−73% Fresh Spoilage: ",
        "During lunch (11:30) & afternoon (14:45) peaks, Nearest spoils ~8.6 fresh orders/day while DQN stays flat at ~2.3.",
        RGBColor(244, 246, 249),
        RGBColor(215, 222, 232),
    )
    _add_callout(
        s12_new,
        6.85,
        5.88,
        5.82,
        1.02,
        "Emergent Priority Rule: ",
        "Without hard-coded rules, DQN defers 76% of non-fresh boxes in busy hours while sending 64% of fresh food immediately.",
        RGBColor(254, 245, 238),
        RGBColor(242, 212, 192),
    )

    # --- Slide 13: Symmetric 2x2 Critical Reflection ---
    crit_idx = _find_slide_by_title(prs, "Flaws")
    if crit_idx is not None:
        _rebuild_slide13_critique(prs.slides[crit_idx])

    # --- Slide 14: Ethics & Safety + Empirical Burnout Cap Proof ---
    eth_idx = _find_slide_by_title(prs, "ETHICS & SAFETY")
    if eth_idx is not None:
        _rebuild_slide14_ethics(prs.slides[eth_idx])

    # --- Slide 15: Live Demo Showstopper ---
    _rebuild_demo_slide(prs.slides[-1], dash_img)

    # --- Add clean consistent slide numbers & footer on Slides 2..14 ---
    total_slides = len(prs.slides)
    for idx in range(1, total_slides - 1):
        _add_slide_footer(prs.slides[idx], idx + 1, total_slides)

    prs.save(pptx_path)
    print(f"Successfully updated {pptx_path} ({total_slides} slides)")

    sub_copy = os.path.join("submission", os.path.basename(pptx_path))
    if os.path.isdir("submission"):
        shutil.copy2(pptx_path, sub_copy)
        print(f"Synced updated copy to {sub_copy}")


if __name__ == "__main__":
    patch_presentation("Learning to Dispatch Rescued Food-redesigned.pptx")
