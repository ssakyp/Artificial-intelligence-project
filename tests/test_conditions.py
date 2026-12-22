import math

import pytest

from baselines.heuristics import get_baseline_policy
from env.conditions import (
    DOWNTOWN,
    DOWNTOWN_RADIUS_KM,
    SERVICE_MIN,
    ConditionSettings,
    ConstructionZone,
    TripOutcome,
    Weather,
    crosses_circle,
    measure_downtown_share,
)
from env.data_loader import haversine_km
from env.food_rescue_env import FoodRescueEnv

FINAL_STATUSES = {"delivered", "spoiled", "expired"}


def run_day(conditions, policy_name="nearest", seed=1000, n_orders=60, n_drivers=12):
    env = FoodRescueEnv(n_orders=n_orders, n_drivers=n_drivers, seed=seed, conditions=conditions)
    policy = get_baseline_policy(policy_name, seed=seed)
    obs, _ = env.reset(seed=seed)
    done = False
    while not done:
        obs, _, done, _, _ = env.step(policy.select_action(obs, env))
    return env


@pytest.mark.parametrize("seed", [1000, 1001, 1002])
def test_all_conditions_off_matches_ideal(seed):
    ideal_metrics = run_day(None, seed=seed).compute_metrics()
    without_conditions = run_day(ConditionSettings.only(), seed=seed).compute_metrics()
    assert {key: without_conditions[key] for key in ideal_metrics} == ideal_metrics


@pytest.mark.parametrize("seed", range(1000, 1030))
def test_all_conditions_off_matches_ideal_at_city_scale(seed):
    ideal_metrics = run_day(None, seed=seed, n_orders=500, n_drivers=50).compute_metrics()
    without_conditions = run_day(
        ConditionSettings.only(), seed=seed, n_orders=500, n_drivers=50
    ).compute_metrics()
    assert {key: without_conditions[key] for key in ideal_metrics} == ideal_metrics


def test_every_policy_gets_the_same_day():
    nearest = run_day(ConditionSettings(), "nearest").day
    first_come = run_day(ConditionSettings(), "fcfs").day
    assert nearest.weather_blocks == first_come.weather_blocks
    assert nearest.zones == first_come.zones
    assert nearest.profiles == first_come.profiles


def test_same_assignment_has_the_same_luck():
    day = run_day(ConditionSettings()).day
    driver_id = next(iter(day.profiles))
    draws = [day.draw_incidents(driver_id, 5, attempt=0, breakdown_risk=0.5) for _ in range(2)]
    assert draws[0] == draws[1]


@pytest.mark.parametrize("seed", range(1000, 1010))
def test_every_order_ends_in_one_final_state(seed):
    env = run_day(ConditionSettings(), seed=seed)
    assert {record.status for record in env.order_records} <= FINAL_STATUSES
    delivered = [trip.order_id for trip in env.trip_log if trip.outcome is TripOutcome.DELIVERED]
    assert len(delivered) == len(set(delivered))
    assert len(delivered) == sum(record.status == "delivered" for record in env.order_records)


@pytest.mark.parametrize("seed", range(1000, 1010))
def test_drivers_never_overlap_trips(seed):
    env = run_day(ConditionSettings(), seed=seed)
    last_end = {}
    for trip in env.trip_log:
        assert trip.start_time >= last_end.get(trip.driver_id, 0)
        last_end[trip.driver_id] = trip.end_time


@pytest.mark.parametrize("name", ["weather", "traffic", "construction", "parking", "fuel"])
def test_condition_alone_makes_some_plans_longer(name):
    settings = ConditionSettings.only(name)
    if name == "weather":
        settings = ConditionSettings(**{**vars(settings), "forced_weather": Weather.SNOW})
    longer = 0
    for seed in range(1000, 1005):
        env = run_day(settings, seed=seed)
        for driver_state in env.driver_states:
            for order in env.orders:
                for minute in (600, 700, 800):
                    env.current_time = minute
                    start = (driver_state.lat, driver_state.lon)
                    fuel_km = env.day.profiles[driver_state.driver.driver_id].starting_fuel_km
                    plan = env.day.plan_trip(
                        driver_state.driver.driver_id, order, start=start, fuel_km=fuel_km, minute=minute
                    )
                    env_day, env.day = env.day, None
                    ideal = env.plan_trip(driver_state, order)
                    env.day = env_day
                    assert plan.total_min >= ideal.total_min
                    longer += plan.total_min > ideal.total_min
    assert longer > 0


@pytest.mark.parametrize(
    ("name", "metric"),
    [("breakdown", "breakdowns"), ("police", "police_stops"), ("pickup_delay", "pickup_delays")],
)
def test_incident_toggle_controls_its_incident(name, metric):
    with_incident = sum(
        run_day(ConditionSettings(), seed=seed).compute_metrics()[metric] for seed in range(1000, 1010)
    )
    without_incident = sum(
        run_day(ConditionSettings().without(name), seed=seed).compute_metrics()[metric]
        for seed in range(1000, 1010)
    )
    assert with_incident > 0
    assert without_incident == 0


def test_heat_shortens_only_fresh_deadlines():
    ideal = run_day(None)
    hot = run_day(ConditionSettings(**{**vars(ConditionSettings.only("heat")), "forced_weather": Weather.HOT}))
    for cool_order, hot_order in zip(ideal.orders, hot.orders, strict=True):
        if cool_order.perishable:
            assert hot_order.deadline < cool_order.deadline
        else:
            assert hot_order == cool_order


def test_worse_vehicles_and_novices_have_more_risk():
    day = run_day(ConditionSettings()).day
    years = {driver_id: profile.experience_years for driver_id, profile in day.profiles.items()}
    novice, expert = min(years, key=years.get), max(years, key=years.get)
    assert day.experience_factor(novice) > day.experience_factor(expert)


def test_crosses_circle():
    zone = ConstructionZone(lat=40.44, lon=-80.0, radius_km=1.0, start=0, end=1440)
    assert crosses_circle((40.44, -80.1), (40.44, -79.9), zone)
    assert not crosses_circle((40.50, -80.1), (40.50, -79.9), zone)


def test_downtown_share():
    lat, lon = DOWNTOWN
    assert measure_downtown_share(DOWNTOWN, (lat + 0.01, lon)) == pytest.approx(1.0)
    assert measure_downtown_share((lat + 0.2, lon - 0.1), (lat + 0.2, lon + 0.1)) == 0.0
    assert measure_downtown_share((lat + 0.2, lon), (lat + 0.1, lon)) == 0.0
    radius_in_degrees = DOWNTOWN_RADIUS_KM / 111.32
    assert measure_downtown_share(DOWNTOWN, (lat + 2 * radius_in_degrees, lon)) == pytest.approx(0.5)


@pytest.mark.parametrize("seed", range(1000, 1005))
def test_rush_traffic_only_slows_trips_through_downtown(seed):
    env = run_day(ConditionSettings.only("traffic"), seed=seed)
    outside = [
        trip
        for trip in env.trip_log
        if measure_downtown_share(trip.start, trip.pickup) == 0.0
        and measure_downtown_share(trip.pickup, trip.end) == 0.0
    ]
    assert outside
    assert all(trip.delays.traffic_min == 0 for trip in outside)
    assert any(trip.delays.traffic_min > 0 for trip in env.trip_log)


@pytest.mark.parametrize("seed", range(1000, 1005))
def test_trip_time_is_ideal_time_plus_named_delays(seed):
    env = run_day(ConditionSettings(), seed=seed)
    planned = [trip for trip in env.trip_log if trip.outcome is not TripOutcome.BREAKDOWN]
    for trip in planned:
        ideal = max(1, math.ceil(haversine_km(*trip.start, *trip.pickup) / env.speed_km_per_min))
        ideal += math.ceil(haversine_km(*trip.pickup, *trip.end) / env.speed_km_per_min)
        named = sum(vars(trip.delays).values()) + trip.refuel_min
        luck = trip.incidents.police_min + trip.incidents.pickup_delay_min
        assert trip.end_time - trip.start_time == ideal + SERVICE_MIN + named + luck


def test_unknown_condition_is_rejected():
    with pytest.raises(ValueError, match="unknown condition"):
        ConditionSettings.only("volcano")
