"""Generate the 15-slide Final Defense Presentation (FoodRescue_Defense_Slides.pptx)."""

from __future__ import annotations

import os
import pandas as pd
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt


FOREST = RGBColor(20, 40, 29)
OFF_WHITE = RGBColor(246, 244, 238)
TEAL = RGBColor(42, 157, 143)
TERRA = RGBColor(231, 111, 81)
CHARCOAL = RGBColor(40, 44, 42)
MUTED = RGBColor(105, 110, 105)


def _set_bg(slide, color: RGBColor) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def _add_header(slide, tag: str, title: str) -> None:
    tb = slide.shapes.add_textbox(Inches(0.65), Inches(0.35), Inches(11.8), Inches(1.1))
    tf = tb.text_frame
    tf.word_wrap = True
    p0 = tf.paragraphs[0]
    p0.text = tag.upper()
    p0.font.size = Pt(11)
    p0.font.bold = True
    p0.font.color.rgb = TERRA

    p1 = tf.add_paragraph()
    p1.text = title
    p1.font.size = Pt(28)
    p1.font.bold = True
    p1.font.color.rgb = FOREST


def _add_bullets(slide, items: list[str], left=0.65, top=1.55, width=11.8, height=5.3, font_size=16) -> None:
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, text in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = f"•  {text}"
        p.font.size = Pt(font_size)
        p.font.color.rgb = CHARCOAL
        p.space_after = Pt(10)


def build_slides(output_path: str = "submission/FoodRescue_Defense_Slides.pptx") -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1: Title
    s = prs.slides.add_slide(blank)
    _set_bg(s, FOREST)
    tb = s.shapes.add_textbox(Inches(0.9), Inches(1.7), Inches(11.5), Inches(4.2))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "KBTU · ARTIFICIAL INTELLIGENCE · FINAL PROJECT DEFENSE"
    p.font.size = Pt(13)
    p.font.bold = True
    p.font.color.rgb = TERRA
    p2 = tf.add_paragraph()
    p2.text = "Learning to Dispatch Rescued Food"
    p2.font.size = Pt(46)
    p2.font.bold = True
    p2.font.color.rgb = OFF_WHITE
    p3 = tf.add_paragraph()
    p3.text = "Dynamic Volunteer Dispatch with Tabular Q-Learning, Pair-Scoring DQN & Offline CP-SAT"
    p3.font.size = Pt(20)
    p3.font.color.rgb = RGBColor(200, 210, 205)
    p4 = tf.add_paragraph()
    p4.text = "\nSultan Sakyp (Env & CP-SAT)  ·  Nurkin Aidar (Baselines & Q-Learning)  ·  Zhashkeyev Aikhan (DQN & Eval)"
    p4.font.size = Pt(15)
    p4.font.color.rgb = TEAL

    # Slide 2: Team Roles & GitHub Accountability
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "Team & Ownership", "Three Independent Modules, One Integrated System")
    _add_bullets(
        s,
        [
            "Sultan Sakyp (Member 1): FoodGo Zenodo loader, Gymnasium MDP simulator, Haversine travel matrix, synthetic arrival/rejection dynamics, and Google OR-Tools CP-SAT offline oracle.",
            "Nurkin Aidar (Member 2): Random, First-Come-First-Served (FCFS), and Nearest Driver heuristics; state discretization and Tabular Q-Learning agent for 20-order benchmarks.",
            "Zhashkeyev Aikhan (Member 3): Fixed-size k+1 Pair-Scoring DQN (PyTorch), training pipeline (100 & 500 orders), 30-seed evaluation runner, ablations, and matplotlib charts.",
        ],
        font_size=17,
    )

    # Slide 3: Broader Context
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "1 · Broader Context", "~40% of Good Food is Wasted While Shelters Wait")
    _add_bullets(
        s,
        [
            "Scale of the problem: ~40% of edible food in the US is thrown away, while 412 Food Rescue (Pittsburgh) has rescued 30M+ lb since 2015 using volunteer drivers.",
            "Why this is NOT Uber/DoorDash: Volunteers are unpaid, work short 4-hour shifts, cannot be forced to reposition, and decline ~10% of offers.",
            "Impact: Delivering perishable donations before spoilage directly increases meals reaching shelters without recruiting more drivers.",
        ],
        font_size=18,
    )

    # Slide 4: Problem Statement
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "2 · Claims & Problem Statement", "Sequential Decision-Making Under Uncertainty")
    _add_bullets(
        s,
        [
            "Each incoming donation has a pickup/drop-off coordinate, quantity (1–3 units), perishability flag, and spoilage deadline.",
            "Greedy rules (FCFS, Nearest Driver) optimize only the current step—they cannot reserve a driver for an urgent fresh-food burst 10 minutes later.",
            "Research Claim: Formulating dispatch as a Markov Decision Process (MDP) with a fixed k+1 pair-scoring action space lets RL scale from 20 to 500 orders and reveals where lookahead helps vs. where greedy suffices.",
        ],
        font_size=18,
    )

    # Slide 5: Comparative Literature Review
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "3 · Comparative Literature Review", "Real-Time Feasibility vs. Lookahead Capability")
    _add_bullets(
        s,
        [
            "Classical Heuristics (FCFS / Nearest Driver): Real-time O(N), zero training, but myopic under rush-hour spikes.",
            "Offline Optimization (Rubinstein 2020, FoodGo CP-SAT): Achieves theoretical upper bound, but requires full future knowledge—impossible in production.",
            "Volunteer Reliability & Food Rescue AI (Shi et al. AAAI 2020; RescueLens 2025): Highlights volunteer uncertainty and LLM triage; motivates modeling rejection probabilities.",
            "RL Foundations (Watkins & Dayan 1992; Mnih et al. 2015): Standard DQN requires fixed output size, solved here via k+1 pair-scoring.",
        ],
        font_size=16,
    )

    # Slide 6: Approach - MDP
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "4 · Approach & System", "MDP Formulation: (S, A, R, P)")
    _add_bullets(
        s,
        [
            "State S: 6-dim global context (time, rush-hour indicator, pending fresh flag, free driver ratio, freshness, slack) + 6-dim pair features for k=5 closest feasible drivers.",
            "Action Space A (k+1): Slots 0..k-1 assign to the i-th closest feasible driver (hard feasibility filter: capacity, shift, deadline); slot k defers the order 10 minutes (non-blocking).",
            "Reward R: +1.0/unit on time (+2.0/unit fresh priority) | -15.0 fresh spoilage (-2.0 non-fresh) | -0.05/km travel | -0.05 defer.",
            "Transition P: Driver moves to drop-off, becomes busy until completion; 10% synthetic rejection triggers 5-min cooldown.",
        ],
        font_size=16,
    )

    # Slide 7: Pair-Scoring DQN Architecture
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "4 · Approach & System", "Solving Variable Fleet Size with k+1 Pair-Scoring DQN")
    _add_bullets(
        s,
        [
            "Challenge: The number of active orders and free drivers changes every minute—a standard MLP with 50 driver outputs cannot generalize.",
            "Solution: A shared Pair-Net scores each (order, driver_i) feature vector + global state -> Q(s, i) for i=0..k-1; a Wait-Net scores global state -> Q(s, wait).",
            "Training Stability: Double-DQN target, Smooth L1 (Huber) loss, soft Polyak target updates (tau=0.02), and validation checkpoint selection.",
            "Progression: Tabular Q-Learning (20 orders, 800 eps) -> Pair-Scoring DQN (100 orders) -> Warm-Start Transfer (500 orders).",
        ],
        font_size=16,
    )

    # Slide 8: Experimental Design
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "5 · Experimental Design", "FoodGo Dataset, Synthetic Dynamics & 30-Seed Protocol")
    _add_bullets(
        s,
        [
            "Dataset: FoodGo Test Dataset (Zenodo doi:10.5281/zenodo.3801643) — 500 orders (89 perishable), 50 drivers (4-hr shifts, cap 3–5).",
            "Preprocessing: HHMM -> integer minutes; Haversine travel matrix (40 km/h + 4 min service); stratified shift sampling.",
            "Synthetic Regimes: Quiet (uniform arrivals) vs. Busy (lunch & afternoon rush spikes) vs. Mixed; 10% driver rejection probability.",
            "5 Metrics over 30 Held-Out Seeds (1000–1029): Fresh On-Time %, Food Wasted, Avg Delivery Time, Km/Unit, Gap to CP-SAT %.",
        ],
        font_size=16,
    )

    # Slide 9: Results Table (100 Orders)
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "6 · Results", "30-Seed Benchmark on 100 Orders (20 Drivers)")
    df = pd.read_csv("results/summary_30_seeds.csv")
    sub = df[df["n_orders"] == 100]
    lines = []
    for _, r in sub.iterrows():
        lines.append(
            f"{r['policy']}:  Fresh On-Time {r['fresh_on_time_pct_fmt']}%  |  Wasted {r['food_wasted_units_fmt']}  |  Gap to CP-SAT {r['gap_to_cpsat_pct_fmt']}%"
        )
    _add_bullets(s, lines, top=1.6, font_size=15)
    if os.path.exists("results/charts/main_comparison_100.png"):
        s.shapes.add_picture("results/charts/main_comparison_100.png", Inches(1.1), Inches(3.9), width=Inches(11.0))

    # Slide 10: Quiet vs Busy Regimes
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "6 · Results", "Quiet vs. Busy Hour Regime Analysis (100 Orders)")
    if os.path.exists("results/charts/regime_quiet_vs_busy.png"):
        s.shapes.add_picture("results/charts/regime_quiet_vs_busy.png", Inches(0.8), Inches(1.7), width=Inches(6.8))
    _add_bullets(
        s,
        [
            "Quiet Hours: DQN hits 91.21% vs. Nearest Driver 75.21% (+16.00 pp), approaching CP-SAT (99.29%).",
            "Busy Hours: Nearest Driver collapses to 39.66% while DQN sustains 82.78% (+43.12 pp) and lowers waste (47.43 vs. 51.13 u).",
        ],
        left=7.9,
        top=2.0,
        width=4.8,
        font_size=15,
    )

    # Slide 11: Ablation & Scaling
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "6 · Results", "Remove-One-Part Ablation & Scaling (20 -> 500 Orders)")
    if os.path.exists("results/charts/ablation_study.png"):
        s.shapes.add_picture("results/charts/ablation_study.png", Inches(0.6), Inches(1.7), width=Inches(5.9))
    if os.path.exists("results/charts/scaling_20_100_500.png"):
        s.shapes.add_picture("results/charts/scaling_20_100_500.png", Inches(6.8), Inches(1.7), width=Inches(5.9))

    # Slide 12: Mandatory Critique / Flaws
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "6 · Critical Reflection", "Flaws, Failure Modes & Honest Assessment")
    _add_bullets(
        s,
        [
            "Fresh vs. Non-Fresh Trade-Off: Deferring non-fresh orders rescues +36.2% more fresh food on 100 orders but slightly raises total waste (32.03 vs. 30.90 u).",
            "Coarse Tabular State Space: On 20 orders, Q-Learning reaches 85.81% fresh rescue but wastes 8.57 vs. 5.50 units.",
            "Multi-Stop Batching Gap: Single-order MDP dispatch still trails CP-SAT (87.19% vs. 96.16%) because CP-SAT schedules across known future arrivals.",
            "Simulator Assumptions: Synthetic arrival spikes and uniform 10% rejection may differ from real Pittsburgh volunteer behavior.",
        ],
        font_size=16,
    )

    # Slide 13: Ethics & Safety (LO7)
    s = prs.slides.add_slide(blank)
    _set_bg(s, OFF_WHITE)
    _add_header(s, "Ethics & Safety (LO7)", "Fairness & Accountability in Volunteer Logistics")
    _add_bullets(
        s,
        [
            "Shelter Starvation: Distance penalties (-0.05/km) can systematically deprioritize distant, underserved neighborhoods.",
            "Volunteer Burnout: Greedy or learned policies may overload reliable drivers while underutilizing others.",
            "Mitigation: Enforce fairness quotas, cap consecutive dispatches, and keep human coordinators in the loop.",
        ],
        font_size=18,
    )

    # Slide 14: Live Demo
    s = prs.slides.add_slide(blank)
    _set_bg(s, FOREST)
    tb = s.shapes.add_textbox(Inches(0.9), Inches(2.0), Inches(11.5), Inches(3.5))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "LIVE CODE DEMONSTRATION"
    p.font.size = Pt(14)
    p.font.bold = True
    p.font.color.rgb = TERRA
    p2 = tf.add_paragraph()
    p2.text = "python run_demo.py --policy dqn --orders 100 --drivers 20 --k 5 --fresh-penalty -15.0 --reject-prob 0.1 --seed 42"
    p2.font.size = Pt(22)
    p2.font.bold = True
    p2.font.color.rgb = OFF_WHITE
    p3 = tf.add_paragraph()
    p3.text = "\nLoads pre-trained checkpoints (dqn_100.pt / dqn_500.pt / q_table_20.pkl) in < 2 seconds, or runs --train-episodes N live."
    p3.font.size = Pt(16)
    p3.font.color.rgb = TEAL

    prs.save(output_path)
    print(f"Generated slides: {output_path}")


if __name__ == "__main__":
    build_slides()
