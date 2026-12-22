import json
import re
from datetime import datetime, timedelta
from pathlib import Path

import jwt
import pytest
from sqlalchemy import select

from app.core.clock import TBILISI
from app.core.config import Settings, get_settings
from app.core.errors import ErrorKey
from app.core.security import ACCESS_AUDIENCE, create_qr_token
from app.models import Event, EventType, NotificationType
from app.services.jobs import JobReport, run_due_jobs
from tests.conftest import auth

pytestmark = pytest.mark.usefixtures("parking")

NINE = datetime(2026, 10, 7, 9, 0, tzinfo=TBILISI)


def at(hours: float) -> str:
    return (NINE + timedelta(hours=hours)).isoformat()


def book(api, user=1, spot=1, start=1.0, end=3.0):
    """By default: spot A-001, 10:00-12:00. The clock stands at 09:00."""
    body = {"spot_id": spot, "start": at(start), "end": at(end)}
    return api.post("/api/bookings", json=body, headers=auth(user))


def act(api, booking_id, action, body=None, user=1):
    return api.post(f"/api/bookings/{booking_id}/{action}", json=body, headers=auth(user))


def check_in(api, booking_id, user=1, **body):
    return act(api, booking_id, "check-in", {"method": "button", **body}, user)


def cancel(api, booking_id, user=1):
    return api.delete(f"/api/bookings/{booking_id}", headers=auth(user))


def mine(api, user=1):
    return api.get("/api/bookings/me", headers=auth(user)).json()


def notifications(api, user=1):
    return api.get("/api/notifications/me", headers=auth(user)).json()


def spot_status(api, when=None, code="A-001"):
    params = {"at": when} if when else {}
    spots = api.get("/api/zones/1/spots", params=params).json()["spots"]
    return {s["code"]: s["status"] for s in spots}[code]


def assert_error(response, status, key, **params):
    assert (response.status_code, response.json()["detail"]) == (status, key)
    assert params.items() <= response.json()["params"].items()


@pytest.fixture
def run_jobs(session_factory, clock):
    def _run() -> JobReport:
        with session_factory() as session:
            return run_due_jobs(session, clock.now(), get_settings())

    return _run


def events(db, kind):
    return db.scalars(select(Event).where(Event.type == kind)).all()


# --- booking ---


def test_successful_booking(api):
    response = book(api)
    assert response.status_code == 201
    body = response.json()
    assert body["spot_code"] == "A-001"
    assert (body["start"], body["end"], body["status"]) == (at(1), at(3), "booked")
    assert body["check_in_deadline"] == at(1.25)
    assert [b["id"] for b in mine(api)] == [body["id"]]
    assert mine(api, user=2) == []


def test_double_booking_is_rejected(api):
    assert book(api).status_code == 201
    assert_error(book(api, user=2, start=2, end=4), 409, "errors.spot_taken")
    assert book(api, user=2, start=3, end=4).status_code == 201  # back to back


@pytest.mark.parametrize(
    ("start", "end", "key"),
    [
        (-0.1, 1, "errors.start_in_past"),
        (2, 2, "errors.end_before_start"),
        (1, 7.1, "errors.max_duration"),
    ],
)
def test_invalid_times(api, start, end, key):
    assert_error(book(api, start=start, end=end), 422, key)


def test_six_hours_starting_now_is_allowed(api):
    assert book(api, start=0, end=6).status_code == 201


def test_one_active_booking_per_user(api):
    first = book(api).json()["id"]
    assert_error(book(api, spot=5), 409, "errors.active_booking_exists")
    assert cancel(api, first).json()["status"] == "cancelled"
    assert book(api, spot=5).status_code == 201


@pytest.mark.parametrize(
    ("user", "allowed"),
    [(1, {1, 4}), (101, {1, 3, 4}), (102, {1, 2, 4}), (103, {1, 4})],
)
def test_spot_types_by_role(api, user, allowed):
    for spot in (1, 2, 3, 4):
        response = book(api, user=user, spot=spot)
        if spot in allowed:
            assert response.status_code == 201
            cancel(api, response.json()["id"], user)
        else:
            assert_error(response, 403, "errors.spot_type_not_allowed")


def test_unknown_spot_and_malformed_request(api):
    assert_error(book(api, spot=999), 404, "errors.spot_not_found")
    assert_error(book(api, spot=10**12), 422, "errors.validation")
    naive = {"spot_id": 1, "start": "2026-10-07T10:00:00", "end": at(3)}
    response = api.post("/api/bookings", json=naive, headers=auth(1))
    assert_error(response, 422, "errors.validation", fields="start")
    assert_error(api.get("/api/nothing-here"), 404, "errors.not_found")


def test_spot_that_a_simulated_car_will_need_is_taken(api, db):
    """Mock cars ignore app bookings, so their future visits block the spot."""
    for kind, hours in ((EventType.ENTER, 2), (EventType.EXIT, 4)):
        db.add(Event(spot_id=1, type=kind, timestamp=NINE + timedelta(hours=hours), meta={}))
    db.commit()
    assert_error(book(api, start=1, end=3), 409, "errors.spot_taken")  # arrives during
    assert_error(book(api, start=3, end=5), 409, "errors.spot_taken")  # parked at the start
    first = book(api, start=1, end=2).json()["id"]
    assert_error(act(api, first, "extend", {"minutes": 30}), 409, "errors.extend_conflict")
    assert book(api, user=2, start=4, end=5).status_code == 201


def alternative(api, spot=1, user=1, start=1.0, end=3.0):
    params = {"start": at(start), "end": at(end)}
    return api.get(f"/api/spots/{spot}/alternative", params=params, headers=auth(user))


def test_nearest_alternative(api, db):
    # Spots 1-5 are in a row, 1 m apart; a student may use 1, 4 and 5.
    body = alternative(api).json()
    assert (body["spot_id"], body["spot_code"], body["distance_m"]) == (4, "A-004", 3)
    assert "A-004" in body["explanation"]["ka"] and "3 m" in body["explanation"]["en"]
    assert alternative(api, user=101).json()["spot_id"] == 3  # staff
    assert alternative(api, spot=4).json()["spot_id"] == 5

    book(api, user=2, spot=4, start=2, end=4)
    assert alternative(api).json()["spot_id"] == 5
    assert alternative(api, start=0, end=2).json()["spot_id"] == 4  # booked only later
    # A simulated car will need spot 5.
    db.add(Event(spot_id=5, type=EventType.ENTER, timestamp=NINE + timedelta(hours=2), meta={}))
    db.commit()
    assert_error(alternative(api), 404, "errors.no_free_spot")


def test_alternative_skips_a_spot_whose_driver_overstays(api, clock):
    booking = book(api, user=2, spot=4, start=0, end=1).json()["id"]
    check_in(api, booking, user=2)
    clock.advance(65)
    assert alternative(api, start=65 / 60, end=2).json()["spot_id"] == 5


def test_alternative_rejects_bad_requests(api):
    assert_error(alternative(api, spot=999), 404, "errors.spot_not_found")
    assert_error(alternative(api, start=2, end=2), 422, "errors.end_before_start")
    assert_error(api.get("/api/spots/1/alternative"), 401, "errors.not_authenticated")


def test_booking_rules_are_public(api):
    rules = {
        "max_hours": 6,
        "start_tolerance_minutes": 1,
        "check_in_early_minutes": 15,
        "free_cancel_minutes": 30,
    }
    assert api.get("/api/bookings/rules").json() == rules


def test_other_peoples_bookings_are_hidden(api):
    booking = book(api).json()["id"]
    for response in (
        cancel(api, booking, user=2),
        api.get(f"/api/bookings/{booking}/qr", headers=auth(2)),
        api.get(f"/api/bookings/{booking}/qr-token", headers=auth(2)),
        check_in(api, booking, user=2),
        act(api, booking, "check-out", user=2),
        act(api, booking, "extend", {"minutes": 5}, user=2),
    ):
        assert_error(response, 404, "errors.booking_not_found")


# --- check-in and check-out ---


def test_full_visit(api, db, clock):
    booking = book(api).json()["id"]
    assert spot_status(api) == "free"
    assert spot_status(api, at(1)) == "booked"

    clock.advance(45)  # 09:45, the earliest moment
    body = check_in(api, booking, method="plate").json()
    assert (body["status"], body["check_in_method"]) == ("checked_in", "plate")
    assert body["start"] == body["checked_in_at"] == at(0.75)
    assert spot_status(api) == "occupied"
    assert spot_status(api, at(4)) == "free"  # looking ahead, past the booking

    clock.advance(60)
    assert act(api, booking, "check-out").json()["checked_out_at"] == at(1.75)
    assert spot_status(api) == "free"
    assert [e.meta["booking_id"] for e in events(db, EventType.ENTER)] == [booking]
    assert [e.meta["booking_id"] for e in events(db, EventType.EXIT)] == [booking]
    # Leaving early frees the rest of the period.
    assert book(api, user=2, start=2, end=3).status_code == 201


def test_too_early_check_in_is_rejected(api, clock):
    booking = book(api).json()["id"]
    clock.advance(44)
    assert_error(check_in(api, booking), 409, "errors.check_in_too_early", minutes=15)
    assert mine(api)[0]["status"] == "booked"


def test_check_in_after_the_grace_period_is_rejected(api, clock):
    booking = book(api).json()["id"]
    clock.advance(75)  # the job has not run yet
    assert_error(check_in(api, booking), 409, "errors.check_in_too_late")


def test_early_check_in_waits_for_the_previous_driver(api, clock):
    first = book(api, user=1, start=0, end=1).json()["id"]
    second = book(api, user=2, start=1, end=2).json()["id"]
    assert check_in(api, first).status_code == 200
    clock.advance(50)
    assert_error(check_in(api, second, user=2), 409, "errors.spot_occupied")
    act(api, first, "check-out")
    assert check_in(api, second, user=2).status_code == 200


def test_next_driver_checks_out_someone_who_overstayed(api, clock):
    first = book(api, user=1, start=0, end=1).json()["id"]
    second = book(api, user=2, start=1, end=2).json()["id"]
    check_in(api, first)
    clock.advance(65)
    assert check_in(api, second, user=2).status_code == 200
    assert mine(api)[0]["status"] == "checked_out"
    assert spot_status(api) == "occupied"


def test_actions_need_the_right_status(api):
    booking = book(api, start=0, end=2).json()["id"]
    key = "errors.booking_wrong_status"
    assert_error(act(api, booking, "check-out"), 409, key)
    check_in(api, booking)
    assert_error(check_in(api, booking), 409, key)
    assert_error(cancel(api, booking), 409, key)
    act(api, booking, "check-out")
    assert_error(act(api, booking, "extend", {"minutes": 5}), 409, key)
    assert_error(api.get(f"/api/bookings/{booking}/qr", headers=auth(1)), 409, key)


# --- extend ---


def test_extend(api):
    booking = book(api).json()["id"]
    assert act(api, booking, "extend", {"minutes": 30}).json()["end"] == at(3.5)
    assert_error(book(api, user=2, start=3, end=4), 409, "errors.spot_taken")


def test_extend_over_the_next_booking_is_rejected(api):
    booking = book(api).json()["id"]
    assert book(api, user=2, start=3.5, end=4).status_code == 201
    assert_error(act(api, booking, "extend", {"minutes": 31}), 409, "errors.extend_conflict")
    assert mine(api)[0]["end"] == at(3)
    assert act(api, booking, "extend", {"minutes": 30}).status_code == 200


def test_extend_beyond_the_maximum_is_rejected(api):
    booking = book(api, start=1, end=7).json()["id"]
    response = act(api, booking, "extend", {"minutes": 1})
    assert_error(response, 422, "errors.max_duration", hours=6)


# --- background jobs ---


def test_no_show_is_cancelled_automatically(api, db, clock, run_jobs):
    booking = book(api).json()["id"]
    clock.advance(74)
    assert run_jobs().no_shows == 0
    assert spot_status(api) == "booked"

    clock.advance(1)  # 10:15
    assert run_jobs().no_shows == 1
    assert mine(api)[0]["status"] == "no_show"
    assert spot_status(api) == "free"
    (event,) = events(db, EventType.NO_SHOW)
    assert event.meta["booking_id"] == booking
    assert event.timestamp == NINE + timedelta(hours=1.25)
    assert run_jobs() == JobReport(0, 0, 0)
    assert book(api, user=2, start=1.25, end=3).status_code == 201


def test_reminder_with_two_actions(api, clock, run_jobs):
    book(api)
    clock.advance(69)
    assert run_jobs().reminders == 0
    clock.advance(1)  # 10:10
    assert run_jobs().reminders == 1
    assert run_jobs().reminders == 0  # only once

    (reminder,) = notifications(api)
    assert reminder["message_key"] == "notifications.check_in_reminder"
    assert reminder["params"] == {"spot": "A-001"}
    assert reminder["read"] is False
    extend, release = reminder["actions"]
    assert notifications(api, user=2) == []

    # "Extend" really gives more time: the no-show moves from 10:15 to 10:25.
    r = api.request(extend["method"], extend["url"], json=extend["body"], headers=auth(1)).json()
    assert r["end"] == at(3.25)
    assert r["check_in_deadline"] == (NINE + timedelta(minutes=85)).isoformat()
    assert notifications(api)[0]["actions"] == []  # answered
    clock.advance(10)
    assert run_jobs() == JobReport(no_shows=0, reminders=1, check_outs=0)
    assert [len(n["actions"]) for n in notifications(api)] == [2, 0]

    r = api.request(release["method"], release["url"], headers=auth(1))
    assert r.json()["status"] == "cancelled"
    assert [n["actions"] for n in notifications(api)] == [[], []]


def test_marking_notifications_as_read(api, clock, run_jobs):
    def mark(up_to_id, user=1):
        body = {"up_to_id": up_to_id}
        return api.post("/api/notifications/me/read", json=body, headers=auth(user)).json()

    booking = book(api).json()["id"]
    clock.advance(70)
    run_jobs()
    act(api, booking, "extend", {"minutes": 15})
    clock.advance(10)
    run_jobs()
    second, first = notifications(api)
    assert mark(second["id"], user=2) == {"updated": 0}  # not theirs
    assert mark(first["id"]) == {"updated": 1}  # the newer one stays unread
    assert [n["read"] for n in notifications(api)] == [False, True]
    assert mark(second["id"]) == {"updated": 1}


def test_automatic_check_out(api, db, clock, run_jobs):
    booking = book(api, start=0, end=1).json()["id"]
    check_in(api, booking)
    clock.advance(74)
    assert run_jobs().check_outs == 0
    assert spot_status(api) == "occupied"
    clock.advance(300)  # the clock jumps far past the moment
    assert run_jobs().check_outs == 1
    assert mine(api)[0]["checked_out_at"] == at(1.25)
    (event,) = events(db, EventType.EXIT)
    assert event.timestamp == NINE + timedelta(hours=1.25)


# --- QR and login ---


def test_qr_code(api):
    booking = book(api, start=0).json()["id"]
    response = api.get(f"/api/bookings/{booking}/qr", headers=auth(1))
    assert response.headers["content-type"] == "image/svg+xml"
    assert b"<svg" in response.content
    wrong = create_qr_token(booking + 1)
    assert_error(check_in(api, booking, method="qr", qr_token=wrong), 422, "errors.invalid_qr")
    token = api.get(f"/api/bookings/{booking}/qr-token", headers=auth(1)).json()["token"]
    assert token == create_qr_token(booking)
    assert check_in(api, booking, method="qr", qr_token=token).status_code == 200
    # A QR token must not work as a login.
    me = api.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert_error(me, 401, "errors.not_authenticated")


def test_dev_login(api):
    found = api.get("/api/auth/dev-users", params={"role": "student", "q": "user2@"}).json()
    assert [u["id"] for u in found] == [2]
    login = api.post("/api/auth/dev-login", json={"user_id": 2}).json()
    me = api.get("/api/auth/me", headers={"Authorization": f"Bearer {login['access_token']}"})
    assert me.json() == login["user"] == found[0]
    unknown = api.post("/api/auth/dev-login", json={"user_id": 999})
    assert_error(unknown, 404, "errors.user_not_found")


def test_bad_tokens_are_rejected(api):
    claims = {"sub": "1", "aud": ACCESS_AUDIENCE}
    expired = jwt.encode({**claims, "exp": 1}, get_settings().jwt_secret, algorithm="HS256")
    forged = jwt.encode(claims, "another-secret-of-sufficient-length", algorithm="HS256")
    assert_error(api.get("/api/bookings/me"), 401, "errors.not_authenticated")
    for token in (expired, forged, "x"):
        response = api.get("/api/bookings/me", headers={"Authorization": f"Bearer {token}"})
        assert_error(response, 401, "errors.not_authenticated")


def test_production_needs_its_own_secret(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings(app_env="prod", _env_file=None)


# --- zones ---


def test_zone_counts(api):
    booking = book(api, start=0).json()["id"]
    book(api, user=2, spot=5, start=0)
    check_in(api, booking)
    (zone,) = api.get("/api/zones").json()
    counts = {k: zone[k] for k in ("total", "free", "booked", "occupied", "leaving_soon")}
    assert counts == {"total": 5, "free": 3, "booked": 1, "occupied": 1, "leaving_soon": 0}
    assert_error(api.get("/api/zones/9/spots"), 404, "errors.zone_not_found")


# --- i18n ---


@pytest.mark.parametrize("language", ["ka", "en"])
def test_every_message_key_is_translated(language):
    root = Path(__file__).parents[2]
    locale = root / "frontend" / "src" / "locales" / f"{language}.json"
    texts = json.loads(locale.read_text(encoding="utf-8"))
    source = (root / "backend" / "app" / "api" / "notifications.py").read_text(encoding="utf-8")
    action_keys = set(re.findall(r'"(notifications\.actions\.\w+)"', source))
    assert len(action_keys) == 2
    messages = [f"notifications.{kind.value}" for kind in NotificationType]
    for key in [*ErrorKey, *messages, *action_keys]:
        text = texts
        for part in key.split("."):
            text = text[part]
        assert isinstance(text, str) and text
