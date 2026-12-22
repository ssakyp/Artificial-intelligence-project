import pytest

from env.conditions import ConditionSettings, Weather
from frontend.server import _compute_whatif, _parse_conditions, _run_fast_eval, _simulate_trace

SCENARIO = {
    "orders": 40,
    "drivers": 10,
    "k": 5,
    "fresh_penalty": -15.0,
    "reject_prob": 0.1,
    "regime": "mixed",
    "seed": 1003,
}
POLICIES = ("dqn_original", "q_learning", "nearest", "fcfs", "random", "dqn_no_fresh", "dqn")


def test_ideal_is_the_default_mode():
    assert _parse_conditions({}) is None


def test_conditions_are_read_from_fields():
    settings = _parse_conditions({"mode": "realistic", "weather": "snow", "cond_fuel": "0"})
    assert settings.forced_weather is Weather.SNOW
    assert set(settings.enabled_names()) == set(ConditionSettings.names()) - {"fuel"}


@pytest.mark.parametrize("fields", [{"mode": "chaos"}, {"mode": "realistic", "weather": "lava"}])
def test_invalid_conditions_are_rejected(fields):
    with pytest.raises(ValueError):
        _parse_conditions(fields)


@pytest.mark.parametrize("policy", POLICIES)
def test_every_policy_runs_in_realistic_mode(policy):
    trace = _simulate_trace(policy, **SCENARIO, conditions=ConditionSettings())
    fast = _run_fast_eval(policy, **SCENARIO, conditions=ConditionSettings())
    assert trace["metrics"]["fresh_on_time_pct"] == fast["fresh_on_time_pct"]
    assert len({trip["trip_id"] for trip in trace["trips"]}) == len(trace["trips"])
    breakdowns = [event for event in trace["incident_events"] if event["kind"] == "breakdown"]
    assert len(breakdowns) == trace["metrics"]["breakdowns"]


@pytest.mark.parametrize("conditions", [None, ConditionSettings()])
def test_whatif_without_changes_keeps_the_decision(conditions):
    trace = _simulate_trace("dqn", **SCENARIO, conditions=conditions)
    explained = next(event["xai"] for event in trace["decision_events"] if event["xai"]["obs_snapshot"])
    result = _compute_whatif(
        {"policy": "dqn", "orders": 40, "obs_snapshot": explained["obs_snapshot"], "overrides": {}}
    )
    assert result["chosen_slot"] == explained["chosen_slot"]
    assert not result["flipped"]
