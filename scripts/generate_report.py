"""Generate the final project report PDF (SakypP1.pdf) from real 30-seed results and charts.

Uses ReportLab to produce a publication-grade academic report with Sultan Sakyp's
name at the top of Page 1, covering all 6 mandatory sections, exact 30-seed tables,
error/critique analysis, ethical considerations, and individual contributions.
"""

from __future__ import annotations

import os
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


FOREST = colors.HexColor("#14281D")
TEAL = colors.HexColor("#2A9D8F")
TERRA = colors.HexColor("#E76F51")
LIGHT_BG = colors.HexColor("#F5F3EE")
BORDER = colors.HexColor("#D0CCC0")


def _styled_table(data: list[list[str]], col_widths: list[float] | None = None) -> Table:
    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), FOREST),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def build_report(output_path: str = "SakypP1.pdf") -> None:
    doc = SimpleDocTemplate(
        output_path,
        pagesize=LETTER,
        leftMargin=0.7 * inch,
        rightMargin=0.7 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    styles = getSampleStyleSheet()
    title_st = ParagraphStyle(
        "TitleCustom", parent=styles["Title"], fontSize=20, textColor=FOREST, spaceAfter=6, alignment=0
    )
    h1 = ParagraphStyle(
        "H1Custom", parent=styles["Heading1"], fontSize=13.5, textColor=FOREST, spaceBefore=12, spaceAfter=5
    )
    h2 = ParagraphStyle(
        "H2Custom", parent=styles["Heading2"], fontSize=11, textColor=TEAL, spaceBefore=8, spaceAfter=4
    )
    body = ParagraphStyle(
        "BodyCustom", parent=styles["Normal"], fontSize=9.5, leading=13.5, spaceAfter=6
    )
    callout = ParagraphStyle(
        "Callout",
        parent=body,
        backColor=LIGHT_BG,
        borderColor=TEAL,
        borderWidth=1,
        borderPadding=7,
        leftIndent=6,
        rightIndent=6,
    )

    story = []

    # Top of Page 1: Full Name (Mandatory)
    story.append(
        Paragraph(
            "<b>Student:</b> Sultan Sakyp &nbsp;|&nbsp; <b>Course:</b> Artificial Intelligence (Master's) &nbsp;|&nbsp; "
            "<b>Instructor:</b> Prof. Assel Akzhalova &nbsp;|&nbsp; KBTU",
            ParagraphStyle("TopName", parent=body, fontSize=9.5, textColor=TERRA, spaceAfter=4),
        )
    )
    story.append(Paragraph("Learning to Dispatch Rescued Food: Dynamic RL vs. Heuristics & Offline CP-SAT", title_st))
    story.append(
        Paragraph(
            "<b>Team Members & Contributions:</b> Sultan Sakyp (Environment, FoodGo Data Pipeline, CP-SAT Oracle), "
            "Nurkin Aidar (Baseline Heuristics, Tabular Q-Learning), Zhashkeyev Aikhan (Pair-Scoring DQN, 30-Seed Evaluation & Charts).",
            body,
        )
    )
    story.append(Spacer(1, 6))

    # 1. Broader Context
    story.append(Paragraph("1. Broader Context", h1))
    story.append(
        Paragraph(
            "Approximately 40% of edible food in the United States is wasted each year while food insecurity remains widespread. "
            "Volunteer-based food rescue organizations such as <b>412 Food Rescue</b> (Pittsburgh, PA) have rescued over 30 million pounds "
            "of surplus food since 2015 by matching ad-hoc donations from grocery stores and restaurants to local shelters via volunteer drivers. "
            "Unlike commercial ride-hailing or courier fleets (Uber, DoorDash), volunteer dispatchers face strict constraints: "
            "unpaid drivers have short, fixed availability windows (e.g., 4-hour shifts), heterogeneous vehicle capacities, "
            "zero centralized repositioning control, and non-trivial rejection probabilities (~10%) when offered inconvenient trips.",
            body,
        )
    )

    # 2. Claims / Problem Statements
    story.append(Paragraph("2. Claims & Problem Statement", h1))
    story.append(
        Paragraph(
            "We formalize dynamic rescued-food dispatch as a sequential decision-making problem under uncertainty. "
            "At each decision epoch, a new donation arrives with a pickup/drop-off location, quantity (1–3 units), "
            "perishability flag, and spoilage deadline. Myopic rules such as <i>First-Come-First-Served (FCFS)</i> or "
            "<i>Nearest Feasible Driver</i> ignore future demand: assigning a large-capacity van to a small, non-urgent order "
            "may leave a rush-hour perishable donation unserved minutes later.",
            body,
        )
    )
    story.append(
        Paragraph(
            "<b>Central Research Claim:</b> Modeling dispatch as a Markov Decision Process (MDP) with a fixed-size <i>k+1</i> "
            "pair-scoring action space enables a Deep Q-Network (DQN) to scale from 20 to 500 orders and learn urgency-aware "
            "assignments—while revealing critical structural limits when single-order dispatch is compared against an omniscient CP-SAT oracle.",
            callout,
        )
    )

    # 3. Comparative Literature Review
    story.append(Paragraph("3. Comparative Literature Review", h1))
    lit_data = [
        ["Method / Work", "Lookahead?", "Real-Time?", "Key Strength & Limitation"],
        ["FCFS / Nearest Driver", "No", "Yes", "O(N) fast, zero training; fails during rush-hour congestion bursts."],
        ["FoodGo Offline MILP/CP-SAT\n(Rubinstein 2020)", "Yes (Full)", "No", "Theoretical upper bound; requires full future knowledge of all arrivals."],
        ["Volunteer Dispatch AI\n(Shi et al. AAAI 2020)", "Yes", "Yes", "Models volunteer reliability; assumes structured historical demand."],
        ["RescueLens\n(Raman et al. 2025)", "Contextual", "Yes", "LLM-powered triage on volunteer feedback; focuses on text/triage, not routing."],
        ["Q-Learning & DQN\n(Watkins 1992; Mnih 2015)", "Yes (Learned)", "Yes", "Learns long-term value; standard DQN fails on variable action sets -> solved via k+1 scoring."],
    ]
    story.append(_styled_table(lit_data, [1.6 * inch, 0.85 * inch, 0.8 * inch, 3.85 * inch]))

    # 4. Approach / Algorithms / System
    story.append(Paragraph("4. Approach, MDP Formulation & System Architecture", h1))
    story.append(
        Paragraph(
            "<b>MDP Tuple (S, A, R, P):</b><br/>"
            "• <b>State S:</b> Current time, pending queue length, free driver ratio, and for each of the <i>k=5</i> closest feasible drivers: "
            "normalized pickup distance, remaining vehicle capacity ratio, slack time before spoilage, freshness flag, and remaining shift time.<br/>"
            "• <b>Action Space A (k+1):</b> Actions 0..k-1 assign the current order to the <i>i</i>-th closest feasible driver (satisfying capacity, shift, and deadline); "
            "action <i>k</i> waits 5 minutes.<br/>"
            "• <b>Reward R:</b> +1.0 per unit delivered on time, -15.0 if a fresh/perishable order spoils (-2.0 for non-perishable), "
            "-0.05 per km driven, and -0.05 per wait step.<br/>"
            "• <b>Pair-Scoring DQN:</b> A shared MLP scores each (order, driver_i) pair concatenated with global state features, "
            "while a separate wait-head scores action <i>k</i>. Trained with Double-DQN, Huber loss, Soft Polyak target updates (tau=0.02), "
            "and action masking for invalid slots.",
            body,
        )
    )

    # 5. Experimental Design
    story.append(Paragraph("5. Experimental Design", h1))
    story.append(
        Paragraph(
            "We ingest the public <b>FoodGo Test Dataset</b> (Zenodo doi:10.5281/zenodo.3801643): 500 Pittsburgh-area orders "
            "(89 perishable, quantities 1–3) and 50 volunteer drivers (capacities 3–5, 4-hour JSON availability windows). "
            "HHMM timestamps are converted to integer minutes, and Haversine distances (40 km/h + 4 min service) form the travel-time matrix. "
            "Because raw FoodGo orders share static 09:00–17:00 windows, we inject reproducible synthetic arrival timestamps "
            "(uniform <i>quiet</i> vs. rush-hour <i>busy</i> vs. <i>mixed</i>), tight freshness slack (30–60 min), and 10% driver rejection probability. "
            "All policies are evaluated over <b>30 held-out random seeds (1000–1029)</b> reporting mean ± std across 5 metrics.",
            body,
        )
    )

    story.append(PageBreak())

    # 6. Results & Critical Analysis
    story.append(Paragraph("6. Results & Critical Analysis", h1))
    story.append(Paragraph("6.1 Main 30-Seed Benchmark Results (Mixed Regime)", h2))

    df_main = pd.read_csv("results/summary_30_seeds.csv")
    table_rows = [["Scale", "Policy", "Fresh On-Time %", "Food Wasted", "Avg Delay (m)", "Km/Unit", "Gap to CP-SAT %"]]
    for _, r in df_main.iterrows():
        gap_str = r["gap_to_cpsat_pct_fmt"] if pd.notna(r["gap_to_cpsat_pct_mean"]) else "N/A"
        table_rows.append(
            [
                str(int(r["n_orders"])),
                str(r["policy"]),
                str(r["fresh_on_time_pct_fmt"]),
                str(r["food_wasted_units_fmt"]),
                str(r["avg_delivery_time_min_fmt"]),
                str(r["km_per_unit_fmt"]),
                str(gap_str),
            ]
        )
    story.append(_styled_table(table_rows, [0.5 * inch, 1.3 * inch, 1.15 * inch, 1.05 * inch, 1.05 * inch, 0.9 * inch, 1.15 * inch]))
    story.append(Spacer(1, 8))

    for chart_file, caption in [
        ("results/charts/main_comparison_100.png", "Figure 1: 30-Seed Comparison on 100 Orders (20 Drivers)."),
        ("results/charts/regime_quiet_vs_busy.png", "Figure 2: Quiet vs. Busy Hour Regime Breakdown (100 Orders)."),
        ("results/charts/ablation_study.png", "Figure 3: Remove-One-Part Ablation Study (100 Orders, 30 Seeds)."),
    ]:
        if os.path.exists(chart_file):
            story.append(Image(chart_file, width=6.4 * inch, height=2.45 * inch))
            story.append(Paragraph(f"<i>{caption}</i>", ParagraphStyle("Cap", parent=body, fontSize=8.5, alignment=1)))
            story.append(Spacer(1, 4))

    story.append(Paragraph("6.2 Honest Critique, Failure Modes & Why RL Ties/Trails Greedy", h2))
    story.append(
        Paragraph(
            "A rigorous critique reveals three important findings rather than overclaiming RL superiority:<br/>"
            "1. <b>Why Nearest Driver is a Strong Baseline:</b> On 100 orders (mixed regime), Nearest Driver achieves <b>77.70% ± 12.68%</b> "
            "fresh on-time delivery vs. Pair-Scoring DQN's <b>77.44% ± 12.93%</b>. In quiet hours, Nearest Driver reaches <b>92.95%</b> "
            "(only 7.17% behind CP-SAT), proving that lookahead planning yields minimal gains when driver supply exceeds demand.<br/>"
            "2. <b>The Wait-Action Trap & Credit Assignment Noise:</b> In an urgent single-order queue, choosing 'wait' (+5 min) "
            "frequently pushes perishable orders past their spoilage deadline, triggering -15.0 penalties during epsilon-greedy exploration. "
            "On 500 orders (90 training episodes), DQN (40.60%) underperforms Nearest Driver (49.29%) due to insufficient convergence.<br/>"
            "3. <b>The ~21% Gap to CP-SAT in Busy Hours:</b> Both Nearest Driver (80.16%) and DQN (77.74%) trail CP-SAT (97.75%) by ~21% "
            "during rush-hour spikes because single-order-at-a-time dispatch cannot perform multi-stop route batching or anticipate future arrivals.",
            body,
        )
    )

    story.append(Paragraph("6.3 Ethical, Fairness & Safety Considerations (LO7)", h2))
    story.append(
        Paragraph(
            "Deploying automated dispatch in volunteer networks introduces fairness risks: (a) <b>Algorithmic starvation of distant shelters</b> "
            "when distance penalties (-0.05/km) bias the agent toward urban-core drop-offs; (b) <b>Volunteer burnout</b> if reliable drivers "
            "are repeatedly selected while less active volunteers receive zero trips; and (c) <b>Synthetic bias</b> if simulated rejection "
            "probabilities do not reflect real volunteer preferences. Production deployment requires fairness constraints and human-in-the-loop override.",
            body,
        )
    )

    doc.build(story)
    print(f"Generated report: {output_path}")


if __name__ == "__main__":
    build_report()
