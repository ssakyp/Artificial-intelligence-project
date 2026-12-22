from __future__ import annotations

import argparse
import os
import shutil
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import torch

from agents.dqn import DQNAgent
from baselines.heuristics import NearestDriverPolicy
from env.conditions import ConditionSettings
from experiments.evaluate import EVAL_SEEDS, run_policy_episode
from experiments.train import train_dqn

RESULTS_DIR = Path("results")
CHECKPOINT_DIR = Path("checkpoints")
IDEAL = "ideal"
REALISTIC = "realistic"
NEAREST = "Nearest Driver"
ORIGINAL_DQN = "Original DQN"
RETRAINED_DQN = "Retrained DQN"
CONDITIONS_SEEN = "Conditions seen"
CONDITIONS_HIDDEN = "Conditions hidden"
POLICY_LABELS = (NEAREST, ORIGINAL_DQN, RETRAINED_DQN)
FLEET_SIZES = {100: 20, 500: 50}
TRAINING_ORDERS = 100
TRAINING_EPISODES = 240
LEARNING_RATE = 5e-4
DISCOUNT = 0.99
TRAINING_DAYS = 500
VALIDATION_SEEDS = list(range(900, 930))
TRAINING_SEEDS = (42, 342, 642)
CONFIDENCE_Z = 1.96
REPORTED_METRICS = (
    "fresh_on_time_pct",
    "food_wasted_units",
    "avg_delivery_time_min",
    "km_per_unit",
    "overall_delivered_pct",
    "breakdowns",
    "late_deliveries",
    "police_stops",
    "pickup_delays",
    "refuel_stops",
    "episode_reward",
    "slot0_pct",
    "alt_driver_pct",
    "wait_pct",
)


@dataclass(frozen=True)
class TrainingRun:
    seed: int
    sees_conditions: bool

    @property
    def group(self) -> str:
        return CONDITIONS_SEEN if self.sees_conditions else CONDITIONS_HIDDEN

    @property
    def label(self) -> str:
        return f"{self.group}, seed {self.seed}"

    @property
    def checkpoint_name(self) -> str:
        return f"realistic_runs/{'seen' if self.sees_conditions else 'hidden'}_{self.seed}.pt"


TRAINING_RUNS = tuple(
    TrainingRun(seed, sees_conditions) for sees_conditions in (True, False) for seed in TRAINING_SEEDS
)
CHECKPOINT_NAMES = {
    RETRAINED_DQN: "dqn_realistic.pt",
    **{run.label: run.checkpoint_name for run in TRAINING_RUNS},
}


@dataclass(frozen=True)
class Job:
    policy: str
    n_orders: int
    seed: int
    mode: str
    disabled: str = ""

    @property
    def conditions(self) -> ConditionSettings:
        if self.mode == IDEAL:
            return ConditionSettings.only()
        return ConditionSettings().without(self.disabled) if self.disabled else ConditionSettings()


def checkpoint_path(n_orders: int, policy: str) -> str:
    return str(CHECKPOINT_DIR / CHECKPOINT_NAMES.get(policy, f"dqn_{n_orders}.pt"))


def run_job(job: Job) -> dict[str, float | int | str]:
    torch.set_num_threads(1)
    policy = (
        NearestDriverPolicy()
        if job.policy == NEAREST
        else DQNAgent.load(checkpoint_path(job.n_orders, job.policy))
    )
    metrics = run_policy_episode(
        policy,
        n_orders=job.n_orders,
        n_drivers=FLEET_SIZES[job.n_orders],
        seed=job.seed,
        conditions=job.conditions,
    )
    return {
        "mode": job.mode,
        "n_orders": job.n_orders,
        "disabled": job.disabled,
        "policy": job.policy,
        "seed": job.seed,
        **metrics,
    }


def summarize(results: pd.DataFrame, group_columns: Sequence[str]) -> pd.DataFrame:
    grouped = results.groupby(list(group_columns), sort=False)[list(REPORTED_METRICS)]
    means = grouped.mean().add_suffix("_mean")
    deviations = grouped.std(ddof=1).add_suffix("_std")
    return means.join(deviations).round(2).reset_index()


def run_jobs(jobs: Sequence[Job], workers: int) -> pd.DataFrame:
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return pd.DataFrame(pool.map(run_job, jobs, chunksize=4))


def describe_gain(results: pd.DataFrame, policy: str, reference: str) -> str:
    fresh = results.pivot(index="seed", columns="policy", values="fresh_on_time_pct")
    gain = fresh[policy] - fresh[reference]
    margin = CONFIDENCE_Z * gain.std(ddof=1) / len(gain) ** 0.5
    return f"{gain.mean():+.1f} ± {margin:.1f}"


def average_run_group(summary: pd.DataFrame, group: str) -> float:
    is_in_group = summary["policy"].str.startswith(group)
    return float(summary.loc[is_in_group, "fresh_on_time_pct_mean"].mean())


def evaluate(workers: int) -> None:
    comparison = run_jobs(
        [
            Job(policy, n_orders, seed, mode)
            for n_orders in FLEET_SIZES
            for mode in (IDEAL, REALISTIC)
            for policy in POLICY_LABELS
            for seed in EVAL_SEEDS
        ],
        workers,
    )
    comparison.to_csv(RESULTS_DIR / "eval_realistic.csv", index=False)
    summarize(comparison, ("n_orders", "mode", "policy")).to_csv(
        RESULTS_DIR / "summary_realistic.csv", index=False
    )


def measure_effects(workers: int) -> None:
    one_off = run_jobs(
        [
            Job(policy, 100, seed, REALISTIC, disabled)
            for policy in (NEAREST, RETRAINED_DQN)
            for disabled in ("", *ConditionSettings.names())
            for seed in EVAL_SEEDS
        ],
        workers,
    )
    one_off.to_csv(RESULTS_DIR / "eval_condition_off.csv", index=False)
    summarize(one_off, ("policy", "disabled")).to_csv(
        RESULTS_DIR / "summary_condition_off.csv", index=False
    )


def measure_training_runs(workers: int) -> None:
    results = run_jobs(
        [
            Job(policy, TRAINING_ORDERS, seed, REALISTIC)
            for policy in (ORIGINAL_DQN, *(run.label for run in TRAINING_RUNS))
            for seed in EVAL_SEEDS
        ],
        workers,
    )
    results.to_csv(RESULTS_DIR / "eval_training_runs.csv", index=False)
    summarize(results, ("policy",)).to_csv(RESULTS_DIR / "summary_training_runs.csv", index=False)


def train_run(run: TrainingRun) -> None:
    torch.set_num_threads(1)
    train_dqn(
        episodes=TRAINING_EPISODES,
        n_orders=TRAINING_ORDERS,
        n_drivers=FLEET_SIZES[TRAINING_ORDERS],
        seed=run.seed,
        save_path=checkpoint_path(TRAINING_ORDERS, run.label),
        conditions=ConditionSettings(),
        learning_rate=LEARNING_RATE,
        gamma=DISCOUNT,
        training_days=TRAINING_DAYS,
        validation_seeds=VALIDATION_SEEDS,
        include_condition_features=run.sees_conditions,
    )


def keep_best_validated_run(workers: int) -> None:
    labels = [run.label for run in TRAINING_RUNS if run.sees_conditions]
    results = run_jobs(
        [Job(label, TRAINING_ORDERS, seed, REALISTIC) for label in labels for seed in VALIDATION_SEEDS],
        workers,
    )
    rewards = results.groupby("policy")["episode_reward"].mean()
    print(rewards.round(2).to_string())
    shutil.copyfile(
        checkpoint_path(TRAINING_ORDERS, str(rewards.idxmax())),
        checkpoint_path(TRAINING_ORDERS, RETRAINED_DQN),
    )


def train(workers: int) -> None:
    (CHECKPOINT_DIR / "realistic_runs").mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        list(pool.map(train_run, TRAINING_RUNS))
    keep_best_validated_run(workers)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and evaluate under realistic delivery conditions")
    parser.add_argument("command", choices=("train", "evaluate", "effects"))
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    args = parser.parse_args()
    if args.command == "train":
        train(args.workers)
    elif args.command == "evaluate":
        evaluate(args.workers)
    else:
        measure_effects(args.workers)
        measure_training_runs(args.workers)


if __name__ == "__main__":
    main()
