"""The parking assistant on its own: percepts in, ranked recommendations out, with fake tools."""

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from app.ai.agent import (
    Held,
    Kind,
    Need,
    Notice,
    ParkingAssistant,
    Percepts,
    Permission,
    SpotPick,
    ZoneAdvice,
)
from app.core.clock import TBILISI
from app.core.explanation import Explanation
from tests.test_schedule import campus, layout  # noqa: F401 (fixtures)

NOW = datetime(2026, 10, 7, 9, 0, tzinfo=TBILISI)  # a Wednesday
PICK = SpotPick(7, "W1-007", "W1", "regular", walk_m=20, distance_m=110)


@dataclass
class FakeTools:
    peak: bool = True
    zone: ZoneAdvice | None = field(default_factory=lambda: ZoneAdvice("W1", 0.4))
    spot: SpotPick | None = PICK
    allowed: bool = True
    chance: float | None = 0.3
    calls: list = field(default_factory=list)

    def is_peak(self, start, end):
        return self.peak

    def safest_zone(self, start, end):
        return self.zone

    def best_spot(self, start, end, zone, loads):
        self.calls.append(("best_spot", zone, loads))
        return self.spot

    def can_book(self, spot_type, start, end):
        if self.allowed:
            return Permission(True, Explanation(ka="დაშვებულია.", en="Allowed."))
        return Permission(
            False, Explanation(ka="აკრძალულია.", en="Low trust at peak hours."), "errors.x"
        )

    def chance_free(self, spot_id, at):
        return self.chance if at - NOW <= timedelta(hours=3) else None

    def no_show_points(self, booking):
        return -10

    def price(self, spot_type, start, end):
        return Decimal("3.00")


def need(hours_ahead: float = 1, length: float = 2) -> Need:
    start = NOW + timedelta(hours=hours_ahead)
    return Need(start.date(), start, start + timedelta(hours=length), ("Databases",))


def held(booking_id=1, start_in=timedelta(hours=1), checked_in=False) -> Held:
    start = NOW + start_in
    return Held(
        booking_id=booking_id,
        spot_id=3,
        spot_code="W1-003",
        spot_type="regular",
        start=start,
        end=start + timedelta(hours=2),
        checked_in=checked_in,
        check_in_deadline=start + timedelta(minutes=15),
        created_at=NOW - timedelta(days=1),
    )


def percepts(**changes) -> Percepts:
    base = Percepts(
        now=NOW,
        campus_load=0.6,
        zone_load={"W1": 0.7, "C1": 0.2},
        forecast={},
        needs=(),
        bookings=(),
        trust_score=100,
        notices=(),
    )
    return replace(base, **changes)


def decide(tools=None, limit=3, **changes):
    return ParkingAssistant(tools or FakeTools(), limit).decide(percepts(**changes))


def test_a_lecture_gets_a_booking_planned_by_every_module():
    hour = (NOW + timedelta(hours=1)).replace(minute=0)
    tools = FakeTools()
    (r,) = decide(tools, needs=(need(),), forecast={hour: {"W1": 0.8, "C1": 0.3}})
    assert r.kind is Kind.BOOK and r.spot_code == "W1-007" and r.price == Decimal("3.00")
    assert [(c.area, c.method) for c in r.contributions] == [
        ("search", "minimax_alpha_beta"),
        ("machine_learning", "regression"),
        ("search", "astar"),
        ("knowledge", "forward_chaining"),
        ("uncertainty", "naive_bayes_hmm"),
    ]
    # A* searched in the section that Minimax chose, with the forecast as its congestion.
    assert tools.calls == [("best_spot", "W1", {"W1": 0.8, "C1": 0.3})]
    assert r.action.method == "POST" and r.action.url == "/api/bookings"
    assert r.action.body == {
        "spot_id": 7,
        "start": r.start.isoformat(),
        "end": r.end.isoformat(),
    }
    assert "W1-007" in r.explanation.en and "3,00 ₾" in r.explanation.ka


def test_outside_peak_hours_minimax_is_not_asked():
    (r,) = decide(FakeTools(peak=False), needs=(need(),))
    assert "minimax_alpha_beta" not in [c.method for c in r.contributions]


def test_far_ahead_the_chance_model_says_nothing():
    (r,) = decide(needs=(need(hours_ahead=30),))
    assert "naive_bayes_hmm" not in [c.method for c in r.contributions]


def test_without_a_spot_in_the_safest_section_any_section_will_do():
    tools = FakeTools()
    calls = iter([None, PICK])
    tools.best_spot = lambda start, end, zone, loads: tools.calls.append(zone) or next(calls)
    (r,) = decide(tools, needs=(need(),))
    assert tools.calls == ["W1", None] and r.spot_code == "W1-007"


def test_nothing_free_is_said_without_an_action():
    (r,) = decide(FakeTools(spot=None), needs=(need(),))
    assert r.kind is Kind.BOOK and r.action is None and r.spot_code is None
    assert "No spot is free" in r.explanation.en


def test_a_refusal_of_the_knowledge_base_cannot_be_tapped():
    allowed = decide(needs=(need(),))[0]
    refused = decide(FakeTools(allowed=False), needs=(need(),))[0]
    assert refused.action is None and refused.utility == pytest.approx(allowed.utility / 2, 0.01)
    assert "Low trust at peak hours." in refused.explanation.en
    assert refused.title.en == "Not allowed"


def test_sooner_and_riskier_is_more_useful():
    soon, later = decide(needs=(need(1), need(20)))
    assert soon.utility > later.utility
    safe = decide(FakeTools(chance=0.95), needs=(need(1),))[0]
    assert safe.utility < soon.utility


def test_a_lecture_starting_now_comes_before_a_riskier_one_later():
    """Even with a spot that is surely free: the driver needs it now."""

    class Tools(FakeTools):
        def chance_free(self, spot_id, at):
            return 1.0 if at <= NOW + timedelta(hours=1) else None

    now, later = decide(Tools(), needs=(need(0), need(3.5)))
    assert (now.start, later.start) == (NOW, NOW + timedelta(hours=3.5))


def test_a_cancelled_lecture_comes_first_release_the_spot():
    booking = held(start_in=timedelta(hours=5))
    notice = Notice(booking_id=1, title="Databases", day=booking.start.date())
    first, second = decide(needs=(need(),), bookings=(booking,), notices=(notice,))
    assert first.kind is Kind.RELEASE and first.booking_id == 1
    assert first.action.method == "DELETE" and first.action.url == "/api/bookings/1"
    assert first.price == Decimal("3.00")
    assert first.contributions[0].area == "knowledge" and "-10" in first.contributions[0].finding.en
    assert second.kind is Kind.BOOK


def test_no_release_once_the_car_is_there():
    booking = held(start_in=timedelta(minutes=-10), checked_in=True)
    notice = Notice(booking_id=1, title="Databases", day=booking.start.date())
    assert decide(bookings=(booking,), notices=(notice,)) == []


def test_check_in_shortly_before_the_start():
    assert decide(bookings=(held(start_in=timedelta(hours=2)),)) == []
    (r,) = decide(bookings=(held(start_in=timedelta(minutes=20)),))
    assert r.kind is Kind.CHECK_IN and r.action.url == "/bookings" and r.utility == 0.8
    (urgent,) = decide(bookings=(held(start_in=timedelta(minutes=-5)),))
    assert urgent.utility == 1.0
    assert decide(bookings=(held(start_in=timedelta(minutes=-5), checked_in=True),)) == []


def test_with_nothing_planned_park_now():
    (r,) = decide()
    assert r.kind is Kind.PARK_NOW and r.end - r.start == timedelta(hours=2)
    assert "naive_bayes_hmm" not in [c.method for c in r.contributions]


def test_at_most_the_limit_best_first():
    found = decide(needs=tuple(need(h) for h in (1, 5, 30, 50)), limit=3)
    assert len(found) == 3
    assert [r.utility for r in found] == sorted((r.utility for r in found), reverse=True)


def test_every_recommendation_has_a_price_and_both_languages():
    booking = held(start_in=timedelta(minutes=20))
    notice = Notice(booking_id=2, title="AI", day=date(2026, 10, 7))
    other = replace(held(booking_id=2, start_in=timedelta(hours=6)))
    for r in decide(needs=(need(),), bookings=(booking, other), notices=(notice,), limit=5):
        assert isinstance(r.price, Decimal)
        assert r.title.ka and r.title.en and r.explanation.ka and r.explanation.en


# --- the API, on the real campus ---


@pytest.mark.usefixtures("campus")
def test_the_assistant_plans_the_lectures_and_asks_to_release_a_cancelled_one(api):
    from tests.conftest import auth

    assert api.get("/api/agent/recommendations").status_code == 401
    lecture = {"weekday": 2, "start_time": "10:30", "end_time": "11:50", "title": "Databases"}
    lecture = api.post("/api/schedule/lectures", json=lecture, headers=auth(1)).json()

    body = api.get("/api/agent/recommendations", headers=auth(1)).json()
    assert body["percepts"]["lecture_days_without_booking"] == 1
    (book,) = body["recommendations"]
    assert book["kind"] == "book" and float(book["price"]) > 0
    areas = {c["area"] for c in book["contributions"]}
    assert {"search", "knowledge", "uncertainty"} <= areas
    assert all(c["finding"]["ka"] and c["finding"]["en"] for c in book["contributions"])
    booked = api.post("/api/bookings", json=book["action"]["body"], headers=auth(1)).json()

    # Booked: nothing more to do before the start.
    assert api.get("/api/agent/recommendations", headers=auth(1)).json()["recommendations"] == []

    api.post(f"/api/dev/lectures/{lecture['id']}/cancel", json={})
    body = api.get("/api/agent/recommendations", headers=auth(1)).json()
    assert body["percepts"]["cancelled_lectures"] == 1
    (release,) = body["recommendations"]
    assert release["kind"] == "release" and release["booking_id"] == booked["id"]
    assert release["action"] == {
        "method": "DELETE",
        "url": f"/api/bookings/{booked['id']}",
        "body": None,
    }
    assert float(release["price"]) > 0


@pytest.mark.usefixtures("campus")
def test_with_nothing_planned_the_assistant_suggests_parking_now(api):
    from tests.conftest import auth

    (r,) = api.get("/api/agent/recommendations", headers=auth(1)).json()["recommendations"]
    assert r["kind"] == "park_now" and r["action"]["method"] == "POST"
