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

from experiments.realistic import (
    CONDITIONS_HIDDEN,
    CONDITIONS_SEEN,
    ORIGINAL_DQN,
    REALISTIC,
    RETRAINED_DQN,
    average_run_group,
    describe_gain,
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


def _add_realistic_section(story: list, *, h2: ParagraphStyle, body: ParagraphStyle) -> None:
    summary = pd.read_csv("results/summary_realistic.csv")
    effects = pd.read_csv("results/summary_condition_off.csv", keep_default_na=False)
    retrained = effects[effects["policy"] == "Retrained DQN"].set_index("disabled")["fresh_on_time_pct_mean"]
    daily = pd.read_csv("results/eval_realistic.csv")
    small_day, city_day = (daily[(daily["mode"] == REALISTIC) & (daily["n_orders"] == size)] for size in (100, 500))
    runs = pd.read_csv("results/summary_training_runs.csv")
    table_rows = [["Orders", "Conditions", "Policy", "Fresh On-Time %", "Wasted Units", "Breakdowns", "Late"]]
    for row in summary.to_dict("records"):
        table_rows.append(
            [
                str(row["n_orders"]),
                str(row["mode"]).capitalize(),
                str(row["policy"]),
                f"{row['fresh_on_time_pct_mean']:.2f} ± {row['fresh_on_time_pct_std']:.2f}",
                f"{row['food_wasted_units_mean']:.2f} ± {row['food_wasted_units_std']:.2f}",
                f"{row['breakdowns_mean']:.1f}",
                f"{row['late_deliveries_mean']:.1f}",
            ]
        )
    story.append(Paragraph("6.3 Realistic Delivery Conditions", h2))
    story.append(
        Paragraph(
            "The results above assume constant speed and no incidents. We added eleven conditions: rain and snow, hot weather, "
            "rush-hour traffic, construction zones, driver experience (2-10 years), vehicle condition, breakdowns, police stops, "
            "pickup delays, fuel and parking. Their delays and probabilities are our assumptions, because FoodGo has no data on them. "
            "The retrained DQN also sees expected trip time, breakdown risk, driver experience, fuel, weather and traffic. "
            "All policies face the same day for each of the 30 seeds.",
            body,
        )
    )
    story.append(_styled_table(table_rows, [0.55 * inch, 0.85 * inch, 1.2 * inch, 1.35 * inch, 1.35 * inch, 0.9 * inch, 0.6 * inch]))
    story.append(Spacer(1, 6))
    story.append(Image("results/charts/ideal_vs_realistic.png", width=6.3 * inch, height=2.65 * inch))
    story.append(Image("results/charts/condition_effects.png", width=6.3 * inch, height=2.9 * inch))
    story.append(
        Paragraph(
            f"Every DQN clearly beats Nearest Driver, even the original one, which was trained only on ideal days. Retraining on "
            f"realistic days changes fresh on-time by {describe_gain(small_day, RETRAINED_DQN, ORIGINAL_DQN)} points on 100 orders "
            f"(95% interval, so within chance) and by {describe_gain(city_day, RETRAINED_DQN, ORIGINAL_DQN)} points on 500 orders. "
            f"On 100 orders it also raises total waste. We trained each version three times from different seeds: the runs that see "
            f"the conditions average {average_run_group(runs, CONDITIONS_SEEN):.1f}% on 100 orders and the runs that do not see "
            f"them average {average_run_group(runs, CONDITIONS_HIDDEN):.1f}%, so the condition inputs did not help. "
            f"Turning off one condition at a time, parking costs the retrained DQN the most: without it, fresh on-time rises from "
            f"{retrained['']:.1f}% to {retrained['parking']:.1f}%, followed by fuel stops and bad weather. The DQN does worse with "
            "traffic turned off, probably because it was trained with traffic on. CP-SAT is not reported here. It is also an "
            "offline reference rather than a strict upper bound, since it measures pickups from each driver's starting point.",
            body,
        )
    )


def build_report(output_path: str = "submission/SakypP1.pdf") -> None:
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
        ["FoodGo Offline MILP/CP-SAT\n(Rubinstein 2020)", "Yes (Full)", "No", "Strong offline reference; requires full future knowledge of all arrivals."],
        ["Volunteer Dispatch AI\n(Shi et al. AAAI 2020)", "Yes", "Yes", "Models volunteer reliability; assumes structured historical demand."],
        ["RescueLens\n(Raman et al. 2025)", "Contextual", "Yes", "LLM triage on volunteer feedback; focuses on text, not routing."],
        ["Q-Learning & DQN\n(Watkins 1992; Mnih 2015)", "Yes (Learned)", "Yes", "Learns long-term value; variable fleet solved via k+1 pair-scoring."],
    ]
    story.append(_styled_table(lit_data, [1.6 * inch, 0.85 * inch, 0.8 * inch, 3.85 * inch]))

    # 4. Approach / Algorithms / System
    story.append(Paragraph("4. Approach, MDP Formulation & System Architecture", h1))
    story.append(
        Paragraph(
            "<b>MDP Tuple (S, A, R, P):</b><br/>"
            "• <b>State S:</b> 6-dim global context (time of day, rush-hour indicator, pending fresh-order flag, free driver ratio, "
            "current freshness flag, normalized slack) + 6-dim pair features for each of the <i>k=5</i> closest feasible drivers.<br/>"
            "• <b>Action Space A (k+1):</b> Actions 0..k-1 assign the current order to the <i>i</i>-th closest feasible driver; "
            "action <i>k</i> performs a <b>non-blocking 10-minute deferral</b> (pushing the order's ready time forward so urgent fresh donations take priority).<br/>"
            "• <b>Reward R:</b> +1.0/unit on time (+2.0/unit fresh priority bonus), -15.0 fresh spoilage (-2.0 non-fresh), "
            "-0.05/km driven, and -0.05 per deferral.<br/>"
            "• <b>Pair-Scoring DQN:</b> A shared MLP scores each (order, driver_i) pair concatenated with global state features, "
            "while a separate wait-head scores action <i>k</i>. Trained with Double-DQN, Huber loss, Soft Polyak target updates (tau=0.02), "
            "validation checkpoint selection (seeds 900–909), and warm-start transfer from 100 to 500 orders.",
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

    for chart_file, caption, w_in, h_in in [
        ("results/charts/main_comparison_100.png", "Figure 1: 30-Seed Comparison on 100 Orders (20 Drivers).", 6.5, 2.0),
        ("results/charts/spatial_dispatch_map.png", "Figure 2: Pittsburgh Spatial Dispatch Map (Seed 1002: Nearest Driver vs. Pair-Scoring DQN).", 6.5, 2.7),
        ("results/charts/rush_hour_and_behavior.png", "Figure 3: Rush-Hour Arrival/Spoilage Dynamics & Learned Strategic Deferral Behavior.", 6.5, 2.3),
        ("results/charts/regime_quiet_vs_busy.png", "Figure 4: Quiet vs. Busy Hour Regime Breakdown (100 Orders, 30 Seeds).", 5.2, 2.85),
        ("results/charts/ablation_study.png", "Figure 5: Remove-One-Part Ablation Study (100 Orders, 30 Seeds).", 6.3, 2.4),
    ]:
        if os.path.exists(chart_file):
            story.append(Image(chart_file, width=w_in * inch, height=h_in * inch))
            story.append(Paragraph(f"<i>{caption}</i>", ParagraphStyle("Cap", parent=body, fontSize=8.5, alignment=1)))
            story.append(Spacer(1, 4))

    story.append(Paragraph("6.2 Key Findings, Honest Critique & Remaining Limitations", h2))
    story.append(
        Paragraph(
            "After fixing the queue-head blocking bug with non-blocking order deferral and rush/freshness context, RL clearly outperforms "
            "myopic baselines across every benchmark scale while exposing real structural trade-offs:<br/>"
            "1. <b>Substantial Gains Across Scales & Congestion:</b> On 20 orders, Tabular Q-Learning reaches <b>85.81% ± 19.57%</b> fresh on-time "
            "vs. Nearest Driver's <b>58.42%</b>. On 100 orders, Pair-Scoring DQN achieves <b>87.19% ± 6.31%</b> vs. Nearest Driver's <b>50.99% ± 9.43%</b> "
            "(+36.20 pp), cutting average delivery time (61.45 vs. 64.07 min) and km/unit (9.87 vs. 10.44 km). During busy rush hours, Nearest Driver collapses "
            "to <b>39.66%</b> while DQN maintains <b>82.78%</b> (+43.12 pp) and lowers food waste (47.43 vs. 51.13 units). Warm-started DQN also generalizes to 500 orders "
            "(<b>65.39%</b> vs. <b>26.41%</b>).<br/>"
            "2. <b>Fresh vs. Non-Fresh Trade-Off (Honest Flaw):</b> On 100 orders (mixed regime), DQN slightly trades off non-fresh units (32.03 vs. 30.90 wasted units; "
            "5.00% vs. 4.71% CP-SAT delivery-unit gap) because deferring non-fresh orders in rush windows can leave borderline non-fresh orders unserved near shift end. "
            "Similarly, Tabular Q-Learning on 20 orders rescues 85.81% fresh orders but wastes 8.57 vs. 5.50 total units due to coarse state discretization.<br/>"
            "3. <b>Ablation Proof & Single-Order Ceiling:</b> Removing the freshness feature drops DQN from 87.19% to <b>70.16%</b>; removing the spoilage penalty/priority "
            "drops it to <b>57.70%</b> (wait rate falls from 66.51% to 33.09%). Still, single-order dispatch trails the omniscient CP-SAT oracle (96.16%) because CP-SAT "
            "batches orders across future arrivals, and our simulator relies on synthetic rush-hour spikes and uniform 10% driver rejection.",
            body,
        )
    )

    _add_realistic_section(story, h2=h2, body=body)

    story.append(Paragraph("6.4 Ethical, Fairness & Safety Considerations (LO7)", h2))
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
