import csv
from pathlib import Path

import pytest

from agents.dqn import DQNAgent
from baselines.heuristics import get_baseline_policy
from experiments.evaluate import run_policy_episode

ROOT = Path(__file__).resolve().parents[1]
CORE_METRICS = ("fresh_on_time_pct", "food_wasted_units", "avg_delivery_time_min", "km_per_unit")


def load_saved_rows():
    with (ROOT / "results" / "eval_100_orders.csv").open(encoding="utf-8", newline="") as saved_file:
        return {(row["policy"], int(row["seed"])): row for row in csv.DictReader(saved_file)}


@pytest.mark.parametrize("seed", [1000, 1007, 1015, 1029])
@pytest.mark.parametrize("policy_name", ["Nearest Driver", "Pair-Scoring DQN"])
def test_ideal_mode_reproduces_saved_results(policy_name, seed):
    policy = (
        get_baseline_policy("nearest", seed=seed)
        if policy_name == "Nearest Driver"
        else DQNAgent.load(str(ROOT / "checkpoints" / "dqn_100.pt"))
    )
    metrics = run_policy_episode(policy, n_orders=100, n_drivers=20, seed=seed)
    saved = load_saved_rows()[(policy_name, seed)]
    for metric in CORE_METRICS:
        assert metrics[metric] == pytest.approx(float(saved[metric]))
