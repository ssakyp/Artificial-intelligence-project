from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from experiments.realistic import IDEAL, NEAREST, POLICY_LABELS, REALISTIC, RETRAINED_DQN

RESULTS_DIR = Path("results")
CHARTS_DIR = RESULTS_DIR / "charts"
POLICY_COLORS = dict(zip(POLICY_LABELS, ("#64748b", "#2563eb", "#ea580c"), strict=True))
CONDITION_LABELS = {
    "weather": "Rain and snow",
    "heat": "Hot weather",
    "traffic": "Rush traffic",
    "construction": "Construction",
    "experience": "Driver experience",
    "vehicle": "Vehicle condition",
    "breakdown": "Breakdowns",
    "police": "Police stops",
    "pickup_delay": "Pickup delays",
    "fuel": "Fuel",
    "parking": "Parking",
}
BAR_WIDTH = 0.26


def plot_ideal_vs_realistic(summary: pd.DataFrame) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(10, 4.2), sharey=True)
    for axis, n_orders in zip(axes, (100, 500), strict=True):
        rows = summary[summary["n_orders"] == n_orders].set_index(["mode", "policy"])
        for offset, policy in enumerate(POLICY_LABELS):
            means = [rows.loc[(mode, policy), "fresh_on_time_pct_mean"] for mode in (IDEAL, REALISTIC)]
            positions = [group + (offset - 1) * BAR_WIDTH for group in range(2)]
            bars = axis.bar(positions, means, BAR_WIDTH * 0.92, label=policy, color=POLICY_COLORS[policy])
            axis.bar_label(bars, fmt="%.1f", fontsize=9, padding=2)
        axis.set_xticks(range(2), ["Ideal conditions", "Realistic conditions"])
        axis.set_title(f"{n_orders} orders", fontsize=11)
        axis.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Fresh orders delivered on time (%)")
    axes[0].set_ylim(0, 105)
    figure.legend(*axes[0].get_legend_handles_labels(), loc="lower center", ncols=3, frameon=False)
    figure.tight_layout(rect=(0, 0.07, 1, 1))
    figure.savefig(CHARTS_DIR / "ideal_vs_realistic.png", dpi=180)
    plt.close(figure)


def measure_condition_effects(results: pd.DataFrame, policy: str) -> pd.DataFrame:
    fresh = results[results["policy"] == policy].pivot(
        index="seed", columns="disabled", values="fresh_on_time_pct"
    )
    differences = fresh[list(CONDITION_LABELS)].sub(fresh[""], axis=0)
    return pd.DataFrame(
        {"mean": differences.mean(), "margin": 1.96 * differences.std(ddof=1) / len(differences) ** 0.5}
    )


def plot_condition_effects(results: pd.DataFrame) -> None:
    figure, axes = plt.subplots(1, 2, figsize=(10, 4.6), sharex=True, sharey=True)
    order = measure_condition_effects(results, RETRAINED_DQN)["mean"].sort_values().index
    for axis, policy in zip(axes, (NEAREST, RETRAINED_DQN), strict=True):
        effects = measure_condition_effects(results, policy).loc[order]
        axis.barh(
            [CONDITION_LABELS[name] for name in order],
            effects["mean"],
            xerr=effects["margin"],
            color=POLICY_COLORS[policy],
            error_kw={"ecolor": "#94a3b8", "capsize": 2},
        )
        axis.axvline(0, color="#334155", linewidth=0.8)
        axis.set_title(policy, fontsize=11)
        axis.spines[["top", "right"]].set_visible(False)
    figure.supxlabel("Change in fresh orders on time when the condition is off (points, 95% interval)", fontsize=10)
    figure.tight_layout()
    figure.savefig(CHARTS_DIR / "condition_effects.png", dpi=180)
    plt.close(figure)


def main() -> None:
    plot_ideal_vs_realistic(pd.read_csv(RESULTS_DIR / "summary_realistic.csv"))
    plot_condition_effects(pd.read_csv(RESULTS_DIR / "eval_condition_off.csv", keep_default_na=False))


if __name__ == "__main__":
    main()
