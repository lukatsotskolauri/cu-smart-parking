"""The rule tables: every rule on its own, then their effects through the API."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from sqlalchemy.dialects.postgresql import Range

from app.ai.logic import (
    BOOKING_RULES,
    TRUST_RULES,
    BookingFacts,
    TrustFacts,
    allowed_spot_types,
    decide_booking,
    evaluate,
    new_trust_score,
)
from app.core.clock import TBILISI
from app.core.config import Settings, get_settings
from app.models import Booking, BookingStatus, Event, EventType, SpotType, User, UserRole
from app.services.jobs import run_due_jobs
from app.services.rules import is_peak
from tests.conftest import auth
from tests.test_bookings_api import act, assert_error, at, book, cancel, check_in

NINE = datetime(2026, 10, 7, 9, 0, tzinfo=TBILISI)  # a Wednesday

#: Nothing is wrong with this request; the tests change one or two facts at a time.
FINE = BookingFacts(
    role=UserRole.STUDENT,
    spot_type=SpotType.REGULAR,
    now=NINE,
    start=NINE + timedelta(hours=3),
    in_peak=True,
    peak_hours="09:00–13:00",
    trust_score=100,
    active_bookings=0,
    bookings_that_day=0,
    max_per_day=3,
)
DISABLED_SPOT = {"spot_type": SpotType.DISABLED}
STAFF_SPOT = {"spot_type": SpotType.STAFF}
FAR = {"start": NINE + timedelta(hours=1, seconds=1)}
NEAR = {"start": NINE + timedelta(hours=1)}


def fired(**changes) -> list[str]:
    decision, denied = decide_booking(replace(FINE, **changes))
    ids = [r.id for r in decision.rules if r.fired]
    assert decision.allowed is (not ids) is (denied is None)
    return ids


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, []),
        # Spot types
        (DISABLED_SPOT, ["disabled_spots"]),
        ({**DISABLED_SPOT, "role": UserRole.STAFF}, ["disabled_spots"]),
        ({**DISABLED_SPOT, "role": UserRole.ADMIN}, ["disabled_spots"]),
        ({**DISABLED_SPOT, "role": UserRole.DISABLED}, []),
        (STAFF_SPOT, ["staff_spots"]),
        ({**STAFF_SPOT, "role": UserRole.DISABLED}, ["staff_spots"]),
        ({**STAFF_SPOT, "role": UserRole.ADMIN}, ["staff_spots"]),
        ({**STAFF_SPOT, "role": UserRole.STAFF}, []),
        ({"spot_type": SpotType.EV}, []),
        # Numbers of bookings
        ({"active_bookings": 1}, ["one_active_booking"]),
        ({"bookings_that_day": 2}, []),
        ({"bookings_that_day": 3}, ["daily_limit"]),
        # Low trust: all three conditions are needed
        ({"trust_score": 49, **FAR}, ["low_trust_in_peak_hours"]),
        ({"trust_score": 50, **FAR}, []),
        ({"trust_score": 49, **NEAR}, []),
        ({"trust_score": 49, **FAR, "in_peak": False}, []),
        # Several at once, the most important one first
        (
            {**STAFF_SPOT, "trust_score": 0, "active_bookings": 1, "bookings_that_day": 5},
            ["staff_spots", "one_active_booking", "daily_limit", "low_trust_in_peak_hours"],
        ),
    ],
)
def test_booking_rules(changes, expected):
    assert fired(**changes) == expected


def test_the_explanation_names_every_reason_in_both_languages():
    decision, denied = decide_booking(replace(FINE, active_bookings=1, bookings_that_day=3))
    assert denied.key == "errors.active_booking_exists"
    assert decision.explanation.en == (
        "You can have only 1 active booking at a time. At most 3 bookings per day are possible."
    )
    assert decision.explanation.ka.count(".") == 2
    allowed, _ = decide_booking(FINE)
    assert "allowed" in allowed.explanation.en


def test_every_condition_is_reported():
    decision, _ = decide_booking(replace(FINE, trust_score=49, in_peak=False))
    (low_trust,) = [r for r in decision.rules if r.id == "low_trust_in_peak_hours"]
    assert [c.holds for c in low_trust.conditions] == [True, False, True]
    assert low_trust.conditions[0].text.en == "the trust score 49 is below 50"


def test_allowed_spot_types_follow_from_the_rules():
    open_to_all = {SpotType.REGULAR, SpotType.EV}
    assert allowed_spot_types(UserRole.STUDENT) == open_to_all
    # Staff may use VIP spots as well (step 6.5).
    assert allowed_spot_types(UserRole.STAFF) == open_to_all | {SpotType.STAFF, SpotType.VIP}
    assert allowed_spot_types(UserRole.DISABLED) == open_to_all | {SpotType.DISABLED}
    assert allowed_spot_types(UserRole.ADMIN) == open_to_all


def trust_facts(event, minutes_after_start, created_minutes_after_start=-600):
    start = NINE + timedelta(hours=5)
    return TrustFacts(
        event=event,
        at=start + timedelta(minutes=minutes_after_start),
        start=start,
        created_at=start + timedelta(minutes=created_minutes_after_start),
        grace_minutes=15,
    )


@pytest.mark.parametrize(
    ("event", "minutes", "rule", "points"),
    [
        (EventType.NO_SHOW, 15, "no_show", -10),
        (EventType.CANCEL, -300, "early_cancel", 0),
        (EventType.CANCEL, -30, "early_cancel", 0),
        (EventType.CANCEL, -29, "late_cancel", -5),
        (EventType.CANCEL, 10, "late_cancel", -5),
        (EventType.ENTER, -15, "check_in_on_time", 2),
        (EventType.ENTER, 15, "check_in_on_time", 2),
        (EventType.ENTER, 16, None, 0),
        (EventType.EXIT, 60, None, 0),
    ],
)
def test_trust_rules(event, minutes, rule, points):
    facts = trust_facts(event, minutes)
    assert [r.id for r in evaluate(TRUST_RULES, facts)[0]] == ([rule] if rule else [])
    assert new_trust_score(100, facts) == 100 + points


def test_trust_score_stays_between_0_and_150():
    good, bad = trust_facts(EventType.ENTER, 0), trust_facts(EventType.NO_SHOW, 15)
    assert (new_trust_score(149, good), new_trust_score(150, good)) == (150, 150)
    assert (new_trust_score(9, bad), new_trust_score(0, bad)) == (0, 0)


def test_every_rule_is_covered_above():
    """A new rule must get its own cases in this file."""
    assert [r.id for r in BOOKING_RULES] == [
        "disabled_spots",
        "staff_spots",
        "one_active_booking",
        "daily_limit",
        "low_trust_in_peak_hours",
    ]
    assert [r.id for r in TRUST_RULES] == [
        "no_show",
        "early_cancel",
        "late_cancel",
        "check_in_on_time",
    ]


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (0, 1, True),
        (-2, 0, False),  # ends when the peak begins
        (-1, 0.5, True),
        (4, 6, False),  # starts when it ends
        (-2, 6, True),
        (72, 73, False),  # Saturday
        (-24, -20, True),
        (9, 33, True),  # over night into the next morning
    ],
)
def test_peak_hours(start, end, expected):
    period = NINE + timedelta(hours=start), NINE + timedelta(hours=end)
    assert is_peak(*period, Settings(_env_file=None)) is expected


# --- through the API ---


def trust(api, user=1) -> int:
    return api.get("/api/auth/me", headers=auth(user)).json()["trust_score"]


def set_trust(db, score, user=1):
    db.get(User, user).trust_score = score
    db.commit()


@pytest.mark.usefixtures("parking")
class TestApi:
    def test_a_refusal_lists_the_rules(self, api):
        book(api)
        response = book(api, spot=2)
        assert_error(response, 403, "errors.spot_type_not_allowed")
        decision = response.json()["decision"]
        assert decision["allowed"] is False
        assert [r["id"] for r in decision["rules"] if r["fired"]] == [
            "disabled_spots",
            "one_active_booking",
        ]
        assert set(decision["explanation"]) == {"ka", "en"}
        # Other errors have nothing to do with rules.
        assert "decision" not in book(api, spot=999).json()

    def test_daily_limit(self, api):
        for _ in range(2):
            booking = book(api, start=0, end=1).json()["id"]
            check_in(api, booking)
            act(api, booking, "check-out")
        for _ in range(3):  # cancelled bookings do not count
            cancel(api, book(api, spot=5).json()["id"])
        third = book(api, spot=5, start=0, end=1).json()["id"]
        check_in(api, third)
        act(api, third, "check-out")
        assert_error(book(api, start=2), 409, "errors.daily_limit", max_per_day=3)
        assert book(api, start=24, end=25).status_code == 201  # tomorrow

    def test_the_unknown_future_does_not_count(self, api, db):
        """The seeded history goes on after the demo clock."""
        for hour in (6, 8, 10):
            start = NINE + timedelta(hours=hour)
            period = (start, start + timedelta(hours=1))
            db.add(
                Booking(
                    user_id=1,
                    spot_id=5,
                    period=Range(*period, bounds="[)"),
                    status=BookingStatus.CHECKED_OUT,
                    created_at=NINE,
                    checked_in_at=period[0],
                    checked_out_at=period[1],
                )
            )
        db.commit()
        assert book(api).status_code == 201

    def test_low_trust_in_peak_hours(self, api, db):
        set_trust(db, 49)
        response = book(api, start=1.5, end=2)
        assert_error(response, 403, "errors.low_trust_in_peak", low_trust=50, low_trust_hours=1)
        assert book(api, start=4, end=5).status_code == 201  # after the peak
        assert book(api, user=2, start=1.5, end=2).status_code == 201

    def test_no_show_costs_ten_points(self, api, db, clock, session_factory):
        book(api)
        clock.advance(75)
        with session_factory() as session:
            assert run_due_jobs(session, clock.now(), get_settings()).no_shows == 1
        assert trust(api) == 90
        (event,) = db.query(Event).all()
        assert event.meta["trust_change"] == -10

    def test_cancelling(self, api, clock):
        cancel(api, book(api, start=0.5).json()["id"])
        assert trust(api) == 100
        booking = book(api, start=0.5).json()["id"]
        clock.advance(1)
        cancel(api, booking)
        assert trust(api) == 95

    def test_check_in(self, api, db, clock):
        booking = book(api, start=0).json()["id"]
        clock.advance(14)
        assert check_in(api, booking).status_code == 200
        assert trust(api) == 102
        set_trust(db, 149, user=2)
        check_in(api, book(api, user=2, spot=5, start=0.25).json()["id"], user=2)
        assert trust(api, user=2) == 150

    def test_checking_in_late_after_an_extension_earns_nothing(self, api, clock):
        booking = book(api, start=0).json()["id"]
        clock.advance(10)
        act(api, booking, "extend", {"minutes": 15})
        clock.advance(10)
        assert check_in(api, booking).status_code == 200
        assert trust(api) == 100

    def evaluate(self, api, user=1, spot_type="regular", start=1.0, end=3.0):
        body = {"spot_type": spot_type, "start": at(start), "end": at(end)}
        headers = auth(user) if user else {}
        return api.post("/api/rules/evaluate", json=body, headers=headers)

    def test_evaluate_without_booking(self, api, db):
        body = self.evaluate(api).json()
        assert body["decision"]["allowed"] is True
        assert body["trust_score"] == 100
        assert {r["id"]: r["points"] for r in body["trust_rules"]} == {
            "no_show": -10,
            "early_cancel": 0,
            "late_cancel": -5,
            "check_in_on_time": 2,
        }
        assert not any("{" in text for r in body["trust_rules"] for text in r["text"].values())
        assert db.query(Booking).count() == 0
        denied = self.evaluate(api, spot_type="staff").json()["decision"]
        assert denied["allowed"] is False
        assert_error(self.evaluate(api, user=None), 401, "errors.not_authenticated")
        assert_error(self.evaluate(api, end=1), 422, "errors.end_before_start")
