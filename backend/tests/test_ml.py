"""Regression, clustering and the LSTM, without a database."""

from datetime import date, datetime, time, timedelta

import numpy as np
import pytest

from app.ai.ml import clustering
from app.ai.ml.clustering import DriverBooking, Habits, choose_k, habits, name_clusters
from app.ai.ml.features import (
    Calendar,
    LectureSlot,
    calendar_of,
    encode,
    feature_names,
    hour_starts,
    lecture_counts,
    occupancy_by_hour,
    revenue_by_hour,
)
from app.ai.ml.regression import fit, mae
from app.ai.neural.lstm import HORIZON, LstmConfig, calendar_matrix, predict, train, windows
from app.core.clock import TBILISI
from app.services.forecast import train_regression
from app.services.ml_data import HourlyData, ZoneInfo

DAY = date(2026, 10, 5)  # a Monday


def at(hour: float, day: date = DAY) -> datetime:
    return datetime.combine(day, time(), TBILISI) + timedelta(hours=hour)


# --- features ---


def test_hour_starts_are_full_hours():
    hours = hour_starts(at(8.5), at(11))
    assert hours == [at(9), at(10)]


def test_occupancy_is_time_weighted():
    hours = [at(9), at(10)]
    stays = [("A", at(9.5), at(10.25)), ("A", at(8), at(12)), ("B", at(9), at(9.5))]
    found = occupancy_by_hour(stays, {"A": 2, "B": 1}, hours)
    assert found["A", at(9)] == pytest.approx((0.5 + 1) / 2)
    assert found["A", at(10)] == pytest.approx((0.25 + 1) / 2)
    assert found["B", at(9)] == pytest.approx(0.5)
    assert found["B", at(10)] == 0


def test_revenue_counts_in_the_hour_the_cost_was_fixed():
    hours = [at(9), at(10)]
    found = revenue_by_hour([("A", at(9.9), 2.5), ("A", at(9.1), 1.0), ("A", at(11), 9)], hours)
    assert found["A", at(9)] == pytest.approx(3.5)
    assert ("A", at(10)) not in found


def test_lecture_counts_skip_cancelled_dates():
    slots = [
        LectureSlot(0, time(9), time(10, 30)),
        LectureSlot(0, time(9, 15), time(11), frozenset({DAY})),
    ]
    counts = lecture_counts(slots, [DAY, DAY + timedelta(days=7)])
    assert counts[DAY, 9, "start"] == 1 and counts[DAY, 10, "end"] == 1
    assert counts[DAY + timedelta(days=7), 9, "start"] == 2
    calendar = calendar_of(at(9), counts, frozenset({DAY}))
    assert calendar == Calendar(0, 9, 1, 0, True)


def test_encoding_is_one_hot():
    calendar = Calendar(weekday=2, hour=13, lectures_starting=4, lectures_ending=1, holiday=False)
    row = encode(calendar, "B", ["A", "B"])
    names = feature_names(["A", "B"])
    assert len(row) == len(names) == 2 + 7 + 24 + 3
    values = dict(zip(names, row, strict=True))
    assert values["zone=B"] == 1 and values["zone=A"] == 0
    assert values["weekday=2"] == 1 and sum(values[f"weekday={d}"] for d in range(7)) == 1
    assert values["hour=13"] == 1 and values["lectures_starting"] == 4


# --- regression ---


def synthetic(days: int = 21, zones=("A", "B")) -> HourlyData:
    """Weekdays are busy from 9 to 17, more so in zone A and on days with lectures; weekends and
    the holiday are empty."""
    hours = hour_starts(at(0), at(24 * days))
    holiday = DAY + timedelta(days=9)
    calendars, occupancy, revenue = {}, {}, {}
    for hour in hours:
        busy = hour.weekday() < 5 and 9 <= hour.hour < 17 and hour.date() != holiday
        lectures = 6 if busy and hour.hour in (9, 11) else 0
        calendars[hour] = Calendar(hour.weekday(), hour.hour, lectures, lectures // 2,
                                   hour.date() == holiday)  # fmt: skip
        for zone in zones:
            level = (0.9 if zone == "A" else 0.5) if busy else 0.02
            occupancy[zone, hour] = level
            revenue[zone, hour] = level * 4
    infos = [ZoneInfo(z, z, z, 10) for z in zones]
    return HourlyData(infos, hours, calendars, occupancy, revenue)


def test_boosting_learns_what_linear_regression_cannot():
    data = synthetic()
    cut = data.hours[24 * 14]
    train_hours = [h for h in data.hours if h < cut]
    test_hours = [h for h in data.hours if h >= cut]
    models, metrics, predictions = train_regression(data, train_hours, test_hours)
    for target in ("occupancy", "revenue"):
        assert set(models[target]) == {"linear", "boosting"}
        boosting, linear = metrics[target]["boosting"]["mae"], metrics[target]["linear"]["mae"]
        assert boosting < linear < metrics[target]["average"]["mae"]
    assert metrics["occupancy"]["boosting"]["mae"] < 0.1
    assert len(predictions["occupancy", "boosting"]) == len(test_hours) * 2


def test_predictions_stay_within_bounds():
    x = [[0.0], [1.0], [2.0]]
    model = fit("occupancy", "linear", x, [0.0, 0.6, 1.2])
    assert list(model.predict([[-5.0], [9.0]])) == [0.0, 1.0]
    revenue = fit("revenue", "linear", x, [0.0, 1.0, 2.0])
    assert revenue.predict([[-5.0]])[0] == 0.0 and revenue.predict([[9.0]])[0] > 2


def test_mae():
    assert mae([1, 2, 3], [1, 4, 0]) == pytest.approx(5 / 3)


# --- clustering ---


def booking(user, day, arrive=9.0, stay=4.0, no_show=False, vip=False, late=0):
    start = at(arrive, day)
    if no_show:
        return DriverBooking(user, start, None, None, True, vip, None)
    enter = start + timedelta(minutes=late)
    return DriverBooking(user, start, enter, enter + timedelta(hours=stay), False, vip, late)


def test_habits_of_a_driver():
    days = [DAY + timedelta(days=n) for n in (0, 1, 7, 8)]
    own = [
        booking(1, d, arrive=9.5, late=10 if i == 0 else 0, vip=i < 2) for i, d in enumerate(days)
    ]
    own.append(booking(1, DAY + timedelta(days=2), no_show=True))
    (found,) = habits(own + [booking(2, DAY)], weeks=2)  # driver 2: too few bookings
    assert found.user_id == 1
    # One check-in 10 minutes late, three at 09:30.
    assert found.arrival_hour == pytest.approx(9.5 + 10 / 60 / 4)
    assert found.stay_hours == pytest.approx(4)
    assert found.days_per_week == pytest.approx(2)
    assert found.no_show_rate == pytest.approx(0.2)
    assert found.vip_share == pytest.approx(0.5)
    assert found.minutes_late == pytest.approx(2.5)


def three_groups(seed: int = 0) -> list[Habits]:
    rng = np.random.default_rng(seed)
    names = clustering.FEATURES
    groups = [
        dict(zip(names, (8.5, 6, 4.5, 0.03, 0.0, 0), strict=True)),
        dict(zip(names, (14, 3, 3, 0.05, 0.0, 2), strict=True)),
        dict(zip(names, (10, 2, 0.6, 0.3, 0.0, 8), strict=True)),
    ]
    points = []
    for g, center in enumerate(groups):
        for n in range(20):
            noisy = {k: v + rng.normal(0, 0.05 * (abs(v) + 0.1)) for k, v in center.items()}
            points.append(Habits(user_id=g * 100 + n, **noisy))
    return points


def test_silhouette_finds_the_three_groups():
    points = three_groups()
    found = clustering.fit(points)
    assert found.choices[0].k == 2 and len(found.choices) == 7
    best = max(found.choices, key=lambda c: c.silhouette)
    assert best.k == 3 == len(found.clusters)
    # The elbow: inertia only falls.
    inertias = [c.inertia for c in found.choices]
    assert inertias == sorted(inertias, reverse=True)
    labels = found.assign(points)
    for g in range(3):
        assert len(set(labels[g * 20 : (g + 1) * 20])) == 1
    assert sorted(c.size for c in found.clusters) == [20, 20, 20]


def test_clusters_get_different_readable_names():
    found = clustering.fit(three_groups())
    early, late_morning, afternoon = sorted(found.clusters, key=lambda c: c.center["arrival_hour"])
    assert afternoon.key == "afternoon"
    assert early.key in ("morning_regulars", "early_birds", "long_stays")
    assert late_morning.key in ("occasional", "no_shows", "latecomers", "short_stays")
    assert len({c.key for c in found.clusters}) == 3
    for c in found.clusters:
        assert c.name.ka and c.name.en and c.description.ka and c.description.en
    assert afternoon.description.en.startswith(("Arrive around 13:", "Arrive around 14:"))
    assert "-0%" not in afternoon.description.en


def test_names_never_repeat():
    same = {f: 1.0 for f in clustering.FEATURES}
    raw = {f: 1.0 for f in clustering.FEATURES} | {"arrival_hour": 9.0}
    keys = name_clusters([same] * 12, [raw] * 12)
    assert len(set(keys)) == 12
    assert any(k.startswith("group_") for k in keys)
    assert clustering.text_of("group_3").en == "Group 3"


def test_afternoon_only_after_noon():
    standardized = [{f: 0.0 for f in clustering.FEATURES} | {"arrival_hour": 2.0}]
    morning = [{f: 1.0 for f in clustering.FEATURES} | {"arrival_hour": 9.7}]
    assert name_clusters(standardized, morning) == ["later_arrivals"]


def test_too_few_drivers():
    with pytest.raises(ValueError):
        choose_k(np.zeros((1, 6)))


# --- LSTM ---


def lstm_data(days: int = 12):
    data = synthetic(days, zones=("A",))
    config = LstmConfig(zones=("A",), lecture_scale=6, hidden=8)
    calendar = calendar_matrix([data.calendars[h] for h in data.hours], config.lecture_scale)
    series = {"A": np.array([data.occupancy["A", h] for h in data.hours])}
    return data, config, calendar, series


def test_windows_hold_the_past_and_the_hours_ahead():
    data, config, calendar, series = lstm_data()
    found = windows(config, series, calendar, [10, 48, 60, len(data.hours)])
    assert found.origins == [("A", 48), ("A", 60)]  # too little past, or no hours ahead
    assert tuple(found.past.shape) == (2, 48, 8)
    assert tuple(found.ahead.shape) == (2, HORIZON, 7)
    assert tuple(found.target.shape) == (2, HORIZON)
    assert found.past[0, -1, 0].item() == pytest.approx(series["A"][47])
    assert found.target[1, 0].item() == pytest.approx(series["A"][60])


def test_lstm_learns_the_daily_pattern():
    data, config, calendar, series = lstm_data()
    found = windows(config, series, calendar, range(48, len(data.hours) - HORIZON + 1))
    model, log = train(config, found, epochs=25, patience=25)
    assert log.validation_loss[log.best_epoch - 1] < log.validation_loss[0]
    error = np.abs(predict(model, found) - found.target.numpy()).mean()
    assert error < 0.12
    assert ((predict(model, found) >= 0) & (predict(model, found) <= 1)).all()


def test_lstm_config_round_trip():
    config = LstmConfig(zones=("A", "B"), lecture_scale=3.0)
    assert LstmConfig.from_json(config.to_json()) == config
