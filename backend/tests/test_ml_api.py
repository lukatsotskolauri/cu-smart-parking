"""make train on a small history, the files it writes, and the endpoints that read them."""

import json
from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import Range

from app.core.clock import TBILISI
from app.models import Booking, BookingStatus, Event, EventType, User, UserRole
from app.services import ml_store
from app.services.ml_training import train_all
from tests.conftest import auth
from tests.test_bookings_api import assert_error

pytestmark = pytest.mark.usefixtures("parking")

#: The test clock stands at 2026-10-07 09:00; the history ends the day before.
FIRST_DAY, DAYS = date(2026, 9, 9), 28
#: user -> (spot, arrival hour, hours parked, minutes late)
DRIVERS = {
    1: (1, 9, 4, 0),
    2: (5, 9, 5, 12),
    3: (4, 14, 3, -8),
    101: (3, 8, 8, 0),
    102: (2, 10, 2, 3),
}


def at(day: date, hour: float) -> datetime:
    return datetime.combine(day, time(), TBILISI) + timedelta(hours=hour)


def add_history(db) -> None:
    """Every driver on weekdays; user 3 only on Mondays and Wednesdays, user 102 misses some."""
    for n in range(DAYS):
        day = FIRST_DAY + timedelta(days=n)
        if day.weekday() >= 5:
            continue
        for user, (spot, hour, stay, late) in DRIVERS.items():
            if user == 3 and day.weekday() not in (0, 2):
                continue
            start, end = at(day, hour), at(day, hour + stay)
            no_show = user == 102 and n % 3 == 0
            enter = start + timedelta(minutes=late)
            booking = Booking(
                user_id=user,
                spot_id=spot,
                period=Range(start, end, bounds="[)"),
                status=BookingStatus.NO_SHOW if no_show else BookingStatus.CHECKED_OUT,
                created_at=start - timedelta(days=1),
                checked_in_at=None if no_show else enter,
                checked_out_at=None if no_show else end,
                arrival_delta_minutes=None if no_show else late,
                departure_delta_minutes=None if no_show else 0,
                final_cost=Decimal("3.00") if no_show else Decimal(stay * 2),
            )
            db.add(booking)
            db.flush()
            meta = {"booking_id": booking.id}
            if no_show:
                db.add(Event(spot_id=spot, user_id=user, type=EventType.NO_SHOW,
                             timestamp=start + timedelta(minutes=15), meta=meta))  # fmt: skip
                continue
            db.add(
                Event(spot_id=spot, user_id=user, type=EventType.ENTER, timestamp=enter, meta=meta)
            )
            db.add(Event(spot_id=spot, user_id=user, type=EventType.EXIT, timestamp=end, meta=meta))
    db.commit()


@pytest.fixture
def no_models(tmp_path, monkeypatch):
    monkeypatch.setattr(ml_store, "models_dir", lambda: tmp_path / "models")
    return tmp_path / "models"


@pytest.fixture
def trained(db, clock, no_models):
    add_history(db)
    return train_all(db, clock.now(), no_models, test_days=7, lstm_options={"epochs": 3})


ADMIN = auth(103)
ENDPOINTS = ["/api/forecast/zones", "/api/ml/metrics", "/api/ml/clusters"]


@pytest.mark.parametrize("url", ENDPOINTS)
def test_without_models_a_clear_error(api, no_models, url):
    assert_error(api.get(url, headers=ADMIN), 503, "errors.models_not_trained")


@pytest.mark.parametrize("url", ENDPOINTS)
def test_only_admins_see_the_analytics(api, trained, url):
    assert_error(api.get(url), 401, "errors.not_authenticated")
    for driver in (1, 101):  # a student and a member of staff
        assert_error(api.get(url, headers=auth(driver)), 403, "errors.admin_only")
    assert api.get(url, headers=ADMIN).status_code == 200


def test_broken_models_give_the_same_error(api, trained, no_models):
    (no_models / "metadata.json").write_text("{}", encoding="utf-8")
    assert_error(api.get("/api/ml/metrics", headers=ADMIN), 503, "errors.models_not_trained")


def test_train_writes_every_file_with_metadata(trained, no_models):
    assert {p.name for p in no_models.iterdir()} == set(ml_store.FILES)
    stored = json.loads((no_models / "metadata.json").read_text(encoding="utf-8"))
    assert stored == json.loads(json.dumps(trained))
    assert stored["trained_at"] == "2026-10-07T09:00:00+04:00"
    assert stored["test_from"] == "2026-09-30T00:00:00+04:00"
    assert set(stored["regression"]) == {"occupancy", "revenue"}
    assert set(stored["regression"]["occupancy"]) == {"linear", "boosting", "average"}
    assert set(stored["lstm"]["comparison"]["models"]) == {
        "lstm",
        "linear",
        "boosting",
        "persistence",
    }
    assert stored["lstm"]["weights"] > 1000
    # No user ids in the metadata.
    assert "user_id" not in json.dumps(stored)


def test_clusters_are_stored_on_the_users(db, trained):
    clusters = dict(db.execute(select(User.id, User.driver_cluster)).all())
    assert all(clusters[user] is not None for user in DRIVERS)
    assert clusters[103] is None  # the admin never parked
    assert len(set(clusters.values()) - {None}) == trained["clusters"]["k"]


def test_metrics(api, trained):
    body = api.get("/api/ml/metrics", headers=ADMIN).json()
    assert body["windows"] > 0 and body["lstm_epochs"] == 3
    for name in ("linear", "boosting", "lstm", "persistence"):
        assert len(body["comparison"][name]["mae_by_hours_ahead"]) == 6
    assert body["regression"]["revenue"]["boosting"]["mae"] >= 0
    assert "LSTM" in body["explanation"]["en"] and "LSTM" in body["explanation"]["ka"]


def test_forecast_with_regression(api, trained):
    body = api.get("/api/forecast/zones", params={"hours": 8}, headers=ADMIN).json()
    assert body["model"] == "boosting" and body["area"] == "machine_learning"
    assert body["origin"] == "2026-10-07T09:00:00+04:00"
    (zone,) = body["zones"]
    points = zone["points"]
    assert len(points) == 12 + 8
    past, ahead = points[:12], points[12:]
    assert all(p["actual"] is not None for p in past) and all(p["actual"] is None for p in ahead)
    assert all(0 <= p["predicted"] <= 1 for p in points)
    # 21:00 to 09:00: nobody parks at night, and the history ends yesterday.
    assert all(p["actual"] == 0 for p in past)
    # Ahead: the morning of a weekday, like the history.
    assert max(p["predicted"] for p in ahead) > 0.3
    assert "section A" in body["explanation"]["en"]


def test_forecast_of_revenue_in_money(api, trained):
    body = api.get(
        "/api/forecast/zones", params={"target": "revenue", "model": "linear"}, headers=ADMIN
    ).json()
    point = body["zones"][0]["points"][0]
    assert isinstance(point["predicted"], str) and Decimal(point["predicted"]) >= 0
    assert "GEL" in body["explanation"]["en"] and "₾" in body["explanation"]["ka"]


def test_forecast_with_the_lstm(api, trained):
    body = api.get("/api/forecast/zones", params={"model": "lstm"}, headers=ADMIN).json()
    assert body["area"] == "neural_networks"
    points = body["zones"][0]["points"]
    assert len(points) == 18
    # Forecast from now, and from 6 hours ago to compare with what happened.
    assert [p["predicted"] is None for p in points[:6]] == [True] * 6
    assert all(p["predicted"] is not None for p in points[6:])


@pytest.mark.parametrize(
    ("params", "field"),
    [({"model": "lstm", "hours": 7}, "hours"), ({"model": "lstm", "target": "revenue"}, "target")],
)
def test_the_lstm_has_limits(api, trained, params, field):
    assert_error(
        api.get("/api/forecast/zones", params=params, headers=ADMIN),
        422,
        "errors.validation",
        fields=field,
    )


def test_clusters(api, db, trained):
    body = api.get("/api/ml/clusters", headers=ADMIN).json()
    assert body["mine"]["status"] == "not_enough_data"  # the admin never parked
    assert body["drivers"] == len(body["points"]) == len(DRIVERS)
    assert not any(p["is_me"] for p in body["points"])
    assert len(body["choices"]) >= 1 and body["k"] == len(body["clusters"])
    for cluster in body["clusters"]:
        assert cluster["name"]["ka"] and cluster["name"]["en"]

    # An admin who parks belongs to a cluster like any driver.
    db.get(User, 1).role = UserRole.ADMIN
    db.commit()
    mine = api.get("/api/ml/clusters", headers=auth(1)).json()
    assert mine["mine"]["status"] == "ok"
    assert sum(p["is_me"] for p in mine["points"]) == 1
    name = mine["clusters"][mine["mine"]["cluster"]]["name"]["en"]
    assert name in mine["mine"]["explanation"]["en"]
    assert "09:00" in mine["mine"]["explanation"]["en"]
