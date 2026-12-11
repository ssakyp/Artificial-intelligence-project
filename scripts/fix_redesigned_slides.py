"""Update Learning to Dispatch Rescued Food-redesigned.pptx (Slides 6, 7, 9, 10, 11, 12)
with exact upgraded MDP specs, 30-seed tables, data-driven charts, and honest critique.
"""

from __future__ import annotations

import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt


NAVY = "#1B365D"
ORANGE = "#C84B13"
SLATE = "#64748B"
AMBER = "#D97706"
BLUE_GRAY = "#94A3B8"


def _make_slide9_chart(out_path: str) -> None:
    df = pd.read_csv("results/summary_30_seeds.csv")
    sub = df[df["n_orders"] == 100].copy()
    order = ["CP-SAT (Oracle)", "Pair-Scoring DQN", "Nearest Driver", "Random", "FCFS"]
    sub["policy"] = pd.Categorical(sub["policy"], categories=order, ordered=True)
    sub = sub.sort_values("policy")

    fig, ax = plt.subplots(figsize=(11.6, 4.7), dpi=220)
    fig.patch.set_facecolor("white")
    ax.axis("off")

    headers = ["POLICY", "FRESH ON TIME (%) ↑", "FOOD WASTED ↓", "AVG DELAY ↓", "CP-SAT GAP (%) ↓"]
    col_x = [0.02, 0.21, 0.54, 0.72, 0.87]

    # Header bar
    ax.text(col_x[0], 0.92, headers[0], fontsize=9.5, fontweight="bold", color="#475569")
    ax.text(col_x[1], 0.92, headers[1], fontsize=9.5, fontweight="bold", color="#475569")
    ax.text(col_x[2], 0.92, headers[2], fontsize=9.5, fontweight="bold", color="#475569")
    ax.text(col_x[3], 0.92, headers[3], fontsize=9.5, fontweight="bold", color="#475569")
    ax.text(col_x[4], 0.92, headers[4], fontsize=9.5, fontweight="bold", color="#475569")
    ax.plot([0.01, 0.99], [0.87, 0.87], color="#1E293B", linewidth=1.4)

    y_positions = [0.75, 0.59, 0.43, 0.27, 0.11]
    for y, (_, r) in zip(y_positions, sub.iterrows()):
        pol = str(r["policy"])
        is_dqn = pol == "Pair-Scoring DQN"
        if is_dqn:
            ax.axhspan(y - 0.065, y + 0.08, xmin=0.01, xmax=0.99, color="#FFF3E8", zorder=0)

        txt_col = ORANGE if is_dqn else "#1E293B"
        bar_col = ORANGE if is_dqn else (NAVY if pol == "Nearest Driver" else SLATE)
        fw = "bold" if pol in ("CP-SAT (Oracle)", "Pair-Scoring DQN", "Nearest Driver") else "normal"

        ax.text(col_x[0], y, pol, fontsize=11.0, fontweight="bold" if is_dqn or pol == "CP-SAT (Oracle)" else fw, color=txt_col, va="center")

        # Progress bar + exact text
        mean_f = float(r["fresh_on_time_pct_mean"])
        bar_w = 0.11
        ax.barh(y, bar_w, left=col_x[1], height=0.045, color="#E2E8F0", zorder=1)
        ax.barh(y, bar_w * (mean_f / 100.0), left=col_x[1], height=0.045, color=bar_col, zorder=2)
        ax.text(col_x[1] + bar_w + 0.012, y, f"{r['fresh_on_time_pct_fmt']}%", fontsize=10.0, fontweight="bold", color=txt_col, va="center")

        ax.text(col_x[2], y, r["food_wasted_units_fmt"], fontsize=10.0, fontweight=fw, color=txt_col, va="center")
        ax.text(col_x[3], y, f"{r['avg_delivery_time_min_mean']:.1f} ± {r['avg_delivery_time_min_std']:.1f} m", fontsize=10.0, fontweight=fw, color=txt_col, va="center")
        ax.text(col_x[4], y, f"{r['gap_to_cpsat_pct_fmt']}%", fontsize=10.0, fontweight=fw, color=txt_col, va="center")
        ax.plot([0.01, 0.99], [y - 0.075, y - 0.075], color="#E2E8F0", linewidth=0.8)

    ax.text(
        0.02,
        -0.05,
        "Mean ± std over 30 held-out seeds (1000–1029).\nPair-Scoring DQN beats Nearest Driver by +36.20 pp on Fresh On-Time %, cuts Avg Delay (61.5 vs. 64.1 m), and cuts Km/Unit (9.87 vs. 10.44 km).",
        fontsize=8.8,
        color="#475569",
        va="center",
    )
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.12, 0.98)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.98, bottom=0.06)
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def _make_slide10_chart(out_path: str) -> None:
    rdf = pd.read_csv("results/summary_regimes.csv")
    regimes = ["quiet", "busy"]
    pols = [
        ("Nearest Driver", NAVY),
        ("Pair-Scoring DQN", ORANGE),
        ("CP-SAT (Oracle)", SLATE),
    ]

    fig, ax = plt.subplots(figsize=(10.5, 4.1), dpi=220)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    x = np.arange(len(regimes))
    width = 0.22
    for idx, (pol, col) in enumerate(pols):
        sub = rdf[rdf["policy"] == pol].set_index("regime")
        vals = [float(sub.loc[r, "fresh_on_time_pct_mean"]) for r in regimes]
        bars = ax.bar(x + (idx - 1) * (width + 0.03), vals, width, label=pol, color=col, zorder=3)
        for b, v in zip(bars, vals):
            ax.text(
                b.get_x() + b.get_width() / 2,
                v + 2.2,
                f"{v:.2f}%",
                ha="center",
                va="bottom",
                fontsize=10,
                fontweight="bold",
                color=col,
            )

    ax.set_xticks(x)
    ax.set_xticklabels(["Quiet Hours (Uniform)", "Busy Hours (Rush Spikes)"], fontsize=11, fontweight="bold", color="#1E293B")
    ax.set_ylim(0, 114)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"], fontsize=9.5, color="#475569")
    ax.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.set_title("FRESH FOOD DELIVERED ON TIME (%) — 30 SEEDS", loc="left", fontsize=10, fontweight="bold", color="#475569", pad=12)
    ax.legend(loc="upper right", frameon=False, ncol=3, fontsize=10)

    fig.tight_layout()
    fig.savefig(out_path, dpi=220)
    plt.close(fig)


def _make_slide11_charts(out_abl: str, out_scale: str) -> None:
    adf = pd.read_csv("results/summary_ablation.csv")
    order = ["Full DQN", "No Freshness Feature", "No Spoilage Penalty", "Nearest Driver"]
    labels = ["Full DQN", "No Freshness", "No Spoilage", "Nearest Driver"]
    cols = [ORANGE, AMBER, BLUE_GRAY, NAVY]
    adf_idx = adf.set_index("variant")
    vals = [float(adf_idx.loc[k, "fresh_on_time_pct_mean"]) for k in order]

    fig, ax = plt.subplots(figsize=(5.6, 3.6), dpi=220)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    x = np.arange(len(labels))
    bars = ax.bar(x, vals, width=0.52, color=cols, zorder=3)
    for b, v, col in zip(bars, vals, cols):
        ax.text(
            b.get_x() + b.get_width() / 2,
            v + 2.0,
            f"{v:.2f}%",
            ha="center",
            va="bottom",
            fontsize=9.5,
            fontweight="bold",
            color=col,
        )
    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=9.5, fontweight="bold", color="#1E293B")
    ax.set_ylim(0, 105)
    ax.set_yticks([0, 50, 100])
    ax.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.set_title("A. REMOVE-ONE-PART ABLATION (100 ORDERS, 30 SEEDS)", loc="left", fontsize=9.5, fontweight="bold", color="#334155", pad=10)
    fig.tight_layout()
    fig.savefig(out_abl, dpi=220)
    plt.close(fig)

    df = pd.read_csv("results/summary_30_seeds.csv")
    fig, ax = plt.subplots(figsize=(5.6, 3.6), dpi=220)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    scales = [20, 100, 500]
    for pol, col, lw, zorder in [
        ("Random", BLUE_GRAY, 1.8, 2),
        ("FCFS", "#457B9D", 1.8, 3),
        ("Nearest Driver", NAVY, 2.4, 4),
        ("Pair-Scoring DQN", ORANGE, 2.6, 5),
    ]:
        sub = df[df["policy"] == pol].set_index("n_orders")
        y = [float(sub.loc[s, "fresh_on_time_pct_mean"]) for s in scales]
        ax.plot(["20 Orders", "100 Orders", "500 Orders"], y, marker="o", markersize=6.5, linewidth=lw, color=col, label=pol, zorder=zorder)
        if pol in ("Nearest Driver", "Pair-Scoring DQN"):
            for xi, yi in enumerate(y):
                offset = 4.5 if pol == "Pair-Scoring DQN" else -7.5
                ax.text(xi, yi + offset, f"{yi:.2f}%", ha="center", fontsize=8.5, fontweight="bold", color=col)

    ax.set_ylim(0, 105)
    ax.set_yticks([0, 50, 100])
    ax.grid(axis="y", linestyle="--", alpha=0.35, zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color("#CBD5E1")
    ax.spines["bottom"].set_color("#CBD5E1")
    ax.set_title("B. FRESH ON-TIME % ACROSS PROBLEM SCALES (30 SEEDS)", loc="left", fontsize=9.5, fontweight="bold", color="#334155", pad=10)
    ax.legend(loc="lower left", frameon=False, ncol=2, fontsize=8.5)
    fig.tight_layout()
    fig.savefig(out_scale, dpi=220)
    plt.close(fig)


def _add_callout(slide, left, top, width, height, bold_prefix: str, rest: str, fill_rgb: RGBColor, border_rgb: RGBColor) -> None:
    box = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    box.fill.solid()
    box.fill.fore_color.rgb = fill_rgb
    box.line.color.rgb = border_rgb
    box.line.width = Pt(1)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.18)
    tf.margin_right = Inches(0.18)
    tf.margin_top = Inches(0.12)
    p = tf.paragraphs[0]
    r1 = p.add_run()
    r1.text = bold_prefix
    r1.font.bold = True
    r1.font.size = Pt(12.5)
    r1.font.color.rgb = RGBColor(27, 54, 93)
    r2 = p.add_run()
    r2.text = rest
    r2.font.size = Pt(12.5)
    r2.font.color.rgb = RGBColor(51, 65, 85)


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


def patch_presentation(pptx_path: str) -> None:
    os.makedirs("results/charts", exist_ok=True)
    s9_img = "results/charts/slide9_table_exact.png"
    s10_img = "results/charts/slide10_regime_exact.png"
    s11_abl = "results/charts/slide11_ablation_exact.png"
    s11_scl = "results/charts/slide11_scaling_exact.png"

    _make_slide9_chart(s9_img)
    _make_slide10_chart(s10_img)
    _make_slide11_charts(s11_abl, s11_scl)

    prs = Presentation(pptx_path)

    # --- Update Slide 6 (index 5): MDP Specs ---
    s6 = prs.slides[5]
    _set_textbox_body(
        s6.shapes[9],
        "6-dim global context (time, rush-hour flag, pending fresh flag, free drivers, freshness, slack) + pair features for k=5 closest drivers.",
    )
    _set_textbox_body(
        s6.shapes[11],
        "Slots 0..k−1 assign to i-th closest feasible driver (capacity, shift, deadline); slot k defers order by 10 min (non-blocking).",
    )
    _set_textbox_body(
        s6.shapes[13],
        "+1.0 / unit (+2.0 fresh bonus) · −15.0 fresh spoilage (−2.0 non-fresh) · −0.05/km · −0.05 defer.",
    )

    # --- Update Slide 7 (index 6): Scaling Progression ---
    s7 = prs.slides[6]
    _set_textbox_body(
        s7.shapes[21],
        "Tabular Q-Learning (20 orders, 800 eps) → Pair-Scoring DQN (100 orders) → Warm-Start Transfer (500 orders).",
    )

    # --- Patch Slide 9 (index 8): Benchmark Table ---
    s9 = prs.slides[8]
    for sh in list(s9.shapes):
        if "PICTURE" in str(sh.shape_type):
            sh._element.getparent().remove(sh._element)
    s9.shapes.add_picture(s9_img, Inches(0.65), Inches(1.65), width=Inches(12.0))

    # --- Patch Slide 10 (index 9): Regimes ---
    s10 = prs.slides[9]
    for sh in list(s10.shapes):
        if "PICTURE" in str(sh.shape_type) or ("AUTO_SHAPE" in str(sh.shape_type) and sh.top > Inches(4.0)):
            sh._element.getparent().remove(sh._element)
    s10.shapes.add_picture(s10_img, Inches(0.75), Inches(1.55), width=Inches(11.8))
    _add_callout(
        s10,
        0.75,
        5.85,
        5.7,
        1.1,
        "Quiet Hours: ",
        "DQN reaches 91.21% vs. Nearest Driver 75.21% (+16.00 pp), closing in on offline CP-SAT (99.29%) via non-blocking fresh prioritization.",
        RGBColor(244, 246, 249),
        RGBColor(215, 222, 232),
    )
    _add_callout(
        s10,
        6.85,
        5.85,
        5.7,
        1.1,
        "Busy Hours: ",
        "Nearest Driver collapses to 39.66% while DQN holds 82.78% (+43.12 pp), lowering waste (47.43 vs. 51.13 u) and CP-SAT gap (2.97% vs. 5.09%).",
        RGBColor(254, 245, 238),
        RGBColor(242, 212, 192),
    )

    # --- Patch Slide 11 (index 10): Ablation & Scaling ---
    s11 = prs.slides[10]
    for sh in list(s11.shapes):
        if "PICTURE" in str(sh.shape_type) or ("AUTO_SHAPE" in str(sh.shape_type) and sh.top > Inches(4.0)):
            sh._element.getparent().remove(sh._element)
    s11.shapes.add_picture(s11_abl, Inches(0.65), Inches(1.65), width=Inches(5.85))
    s11.shapes.add_picture(s11_scl, Inches(6.83), Inches(1.65), width=Inches(5.85))
    _add_callout(
        s11,
        0.65,
        5.75,
        5.85,
        1.15,
        "Ablation Proof: ",
        "Removing freshness features drops DQN from 87.19% → 70.16%; removing spoilage penalty drops it to 57.70% (wait rate 66.5% → 33.1%).",
        RGBColor(244, 246, 249),
        RGBColor(215, 222, 232),
    )
    _add_callout(
        s11,
        6.83,
        5.75,
        5.85,
        1.15,
        "City-Scale Generalization: ",
        "Warm-started DQN retains 65.39% on 500 orders vs. Nearest Driver 26.41% (+38.98 pp), cutting waste (443.2 vs. 462.8 u).",
        RGBColor(254, 245, 238),
        RGBColor(242, 212, 192),
    )

    # --- Update Slide 12 (index 11): Honest Critique ---
    s12 = prs.slides[11]
    _set_textbox_body(s12.shapes[8], "01 · FRESH VS. NON-FRESH TRADE-OFF")
    _set_textbox_body(
        s12.shapes[9],
        "Deferring non-fresh orders during rush peaks boosts fresh rescue (+36.2 pp) but slightly raises non-fresh waste on 100 orders (32.03 vs. 30.90 u).",
    )
    _set_textbox_body(s12.shapes[10], "02 · COARSE TABULAR STATE SPACE")
    _set_textbox_body(
        s12.shapes[11],
        "On 20 orders, Q-Learning achieves 85.81% fresh rescue but wastes 8.57 vs. 5.50 units due to 192-state discretization.",
    )
    _set_textbox_body(s12.shapes[12], "03 · MULTI-STOP BATCHING GAP")
    _set_textbox_body(
        s12.shapes[13],
        "Single-order MDP dispatch still trails CP-SAT (87.19% vs. 96.16%) because CP-SAT schedules across known future arrivals.",
    )

    prs.save(pptx_path)
    print(f"Successfully updated {pptx_path}")


if __name__ == "__main__":
    patch_presentation("Learning to Dispatch Rescued Food-redesigned.pptx")
