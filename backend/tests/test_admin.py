"""The admin panel: dashboard, operations, spots, users, rule settings, knowledge base, audit."""

from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.ai.knowledge import KnowledgeChanges, change_knowledge_base, knowledge_base
from app.core.config import get_settings
from app.models import AppSetting, AuditEntry, Booking, User
from app.services import runtime_config
from tests.conftest import auth
from tests.test_bookings_api import NINE, assert_error, book, check_in

pytestmark = pytest.mark.usefixtures("parking")

ADMIN = auth(103)


@pytest.fixture(autouse=True)
def restore_rules():
    """The settings and the knowledge base are shared by the whole process."""
    before = runtime_config.current(get_settings())
    yield
    for name, value in before.items():
        object.__setattr__(get_settings(), name, value)
    change_knowledge_base(KnowledgeChanges({}, {}, frozenset()))


def test_only_admins_see_the_panel(api):
    for path in ("dashboard", "bookings", "spots", "users", "settings", "knowledge", "audit"):
        assert api.get(f"/api/admin/{path}", headers=auth(1)).status_code == 403
        assert api.get(f"/api/admin/{path}", headers=ADMIN).status_code == 200
    assert (
        api.post("/api/admin/users/1/trust", json={"score": 1, "reason": "no"}).status_code == 401
    )


def test_the_dashboard_counts_the_lot_revenue_and_vip(api):
    booking = book(api).json()
    assert api.post(f"/api/bookings/{booking['id']}/pay", headers=auth(1)).status_code in (200, 409)
    body = api.get("/api/admin/dashboard", headers=ADMIN).json()
    (zone,) = body["zones"]
    assert zone["code"] == "A"
    assert zone["total"] == zone["free"] + zone["booked"] + zone["occupied"] == 5
    assert body["lots"][0]["total"] == 5
    assert Decimal(body["revenue"]["net"]) == Decimal(body["revenue"]["paid"]) - Decimal(
        body["revenue"]["refunded"]
    )
    assert body["vip"]["spots"] == 0
    assert body["live_bookings"] == 1


def test_an_admin_checks_in_and_out_for_the_driver(api, clock, session_factory):
    booking = book(api, start=0.2).json()
    clock.advance(10)
    checked_in = api.post(f"/api/admin/bookings/{booking['id']}/check-in", headers=ADMIN)
    assert checked_in.status_code == 200
    assert checked_in.json()["status"] == "checked_in"
    with session_factory() as session:
        assert session.get(Booking, booking["id"]).check_in_method == "admin"
    clock.advance(60)
    out = api.post(f"/api/admin/bookings/{booking['id']}/check-out", headers=ADMIN)
    assert out.json()["status"] == "checked_out"
    # The same rules as for the driver: it is over.
    again = api.post(f"/api/admin/bookings/{booking['id']}/check-out", headers=ADMIN)
    assert_error(again, 409, "errors.booking_wrong_status")

    kinds = [line["kind"] for line in api.get("/api/admin/audit", headers=ADMIN).json()]
    assert {"booked", "check_in", "check_out", "admin_check_in", "admin_check_out"} <= set(kinds)
    lines = api.get("/api/admin/audit", params={"booking_id": booking["id"]}, headers=ADMIN).json()
    admin_lines = [line for line in lines if line["kind"].startswith("admin_")]
    assert all(line["actor"] for line in admin_lines)
    assert [line["at"] for line in lines] == sorted((line["at"] for line in lines), reverse=True)


def test_an_admin_cancels_a_booking(api):
    booking = book(api).json()
    live = api.get("/api/admin/bookings", headers=ADMIN).json()
    assert [b["id"] for b in live] == [booking["id"]]
    assert live[0]["plate"] == "AA-001-BB"
    assert api.get("/api/admin/bookings", params={"q": "A-001"}, headers=ADMIN).json()
    assert not api.get("/api/admin/bookings", params={"q": "nobody"}, headers=ADMIN).json()
    cancelled = api.post(f"/api/admin/bookings/{booking['id']}/cancel", headers=ADMIN)
    assert cancelled.json()["status"] == "cancelled"
    assert api.get("/api/admin/bookings", headers=ADMIN).json() == []
    today = api.get("/api/admin/bookings", params={"scope": "today"}, headers=ADMIN).json()
    assert [b["status"] for b in today] == ["cancelled"]
    missing = api.post("/api/admin/bookings/999/cancel", headers=ADMIN)
    assert_error(missing, 404, "errors.booking_not_found")


def test_a_closed_spot_cannot_be_booked(api, session_factory):
    changed = api.patch("/api/admin/spots/1", json={"is_active": False}, headers=ADMIN)
    assert changed.json()["is_active"] is False
    assert book(api).status_code in (404, 409, 422)
    zones = api.get("/api/admin/spots", headers=ADMIN).json()
    spot = next(s for s in zones[0]["spots"] if s["id"] == 1)
    assert spot["is_active"] is False and spot["status"] is None

    retyped = api.patch("/api/admin/spots/5", json={"type": "vip"}, headers=ADMIN)
    assert retyped.json()["type"] == "vip"
    assert_error(
        api.patch("/api/admin/spots/999", json={"is_active": False}, headers=ADMIN),
        404,
        "errors.spot_not_found",
    )
    closed = api.patch("/api/admin/zones/1", json={"is_active": False}, headers=ADMIN).json()
    assert not any(s["is_active"] for s in closed["spots"])
    with session_factory() as session:
        audit = session.scalars(select(AuditEntry).order_by(AuditEntry.id)).all()
        assert [a.action for a in audit] == ["spot", "spot", "spot"]
        assert audit[0].details == {
            "before": {"is_active": True, "type": "regular"},
            "after": {"is_active": False, "type": "regular"},
        }
        assert audit[2].details["spots"] == 4  # spot 1 was closed already


def test_trust_is_changed_with_a_reason(api, session_factory):
    users = api.get("/api/admin/users", headers=ADMIN).json()
    assert {u["id"] for u in users} >= {1, 2, 3, 101, 102, 103}
    first = next(u for u in users if u["id"] == 1)
    assert first["trust_score"] == 100 and first["cluster"] is None
    assert "user_id" not in first

    no_reason = api.post(
        "/api/admin/users/1/trust", json={"score": 40, "reason": ""}, headers=ADMIN
    )
    assert no_reason.status_code == 422
    too_high = api.post(
        "/api/admin/users/1/trust", json={"score": 151, "reason": "too much"}, headers=ADMIN
    )
    assert too_high.status_code == 422
    changed = api.post(
        "/api/admin/users/1/trust", json={"score": 40, "reason": "Parked badly"}, headers=ADMIN
    )
    assert changed.json()["trust_score"] == 40
    with session_factory() as session:
        assert session.get(User, 1).trust_score == 40
        entry = session.scalars(select(AuditEntry)).one()
        assert (entry.action, entry.user_id, entry.actor_id) == ("trust", 1, 103)
        assert entry.details == {"before": 100, "after": 40, "reason": "Parked badly"}
    lines = api.get("/api/admin/audit", params={"user_id": 1}, headers=ADMIN).json()
    assert lines[0]["kind"] == "admin_trust"
    assert lines[0]["details"]["reason"] == "Parked badly"


def test_rule_settings_change_at_runtime(api, session_factory):
    settings = api.get("/api/admin/settings", headers=ADMIN).json()
    grace = next(s for s in settings if s["name"] == "no_show_grace_minutes")
    assert grace["value"] == grace["default"] == get_settings().no_show_grace_minutes

    changed = api.put(
        "/api/admin/settings",
        json={"values": {"no_show_grace_minutes": 25, "no_show_fee": "4.50"}},
        headers=ADMIN,
    ).json()
    values = {s["name"]: s["value"] for s in changed}
    assert values["no_show_grace_minutes"] == 25 and values["no_show_fee"] == "4.50"
    assert get_settings().no_show_grace_minutes == 25
    assert get_settings().no_show_fee == Decimal("4.50")
    # A new booking gets the new grace period.
    booking = book(api).json()
    deadline = NINE + timedelta(hours=1, minutes=25)
    assert booking["check_in_deadline"].startswith(deadline.isoformat()[:16])
    with session_factory() as session:
        stored = session.get(AppSetting, runtime_config.SETTINGS_KEY).value
        assert stored == {"no_show_grace_minutes": 25, "no_show_fee": "4.50"}
        assert session.scalars(select(AuditEntry.action)).all() == ["settings"]

    for bad in (
        {"no_show_grace_minutes": 0},
        {"nope": 1},
        # The reminder must come before the grace period is over.
        {"no_show_grace_minutes": 5, "check_in_reminder_minutes": 10},
    ):
        response = api.put("/api/admin/settings", json={"values": bad}, headers=ADMIN)
        assert_error(response, 422, "errors.validation")
    assert get_settings().no_show_grace_minutes == 25

    reset = api.delete("/api/admin/settings", headers=ADMIN).json()
    assert all(s["value"] == s["default"] for s in reset)
    assert get_settings().no_show_grace_minutes == grace["default"]


def test_stored_settings_are_applied_at_start(db):
    settings = get_settings()
    db.add(
        AppSetting(key=runtime_config.SETTINGS_KEY, value={"booking_max_hours": 4}, updated_at=NINE)
    )
    db.add(
        AppSetting(
            key=runtime_config.KNOWLEDGE_KEY,
            value={"parameters": {"low_trust": 60}, "points": {}, "disabled": ["early_cancel"]},
            updated_at=NINE,
        )
    )
    db.flush()
    runtime_config.load(db, settings)
    assert settings.booking_max_hours == 4
    assert knowledge_base().parameters["low_trust"].value == 60
    assert "early_cancel" not in knowledge_base().rules


def test_invalid_stored_settings_are_ignored(db):
    before = get_settings().booking_max_hours
    db.add(
        AppSetting(
            key=runtime_config.SETTINGS_KEY, value={"booking_max_hours": 99}, updated_at=NINE
        )
    )
    db.flush()
    runtime_config.load(db, get_settings())
    assert get_settings().booking_max_hours == before


def test_knowledge_base_rules_are_edited(api, clock):
    kb = api.get("/api/admin/knowledge", headers=ADMIN).json()
    no_show = next(r for r in kb["rules"] if r["id"] == "no_show")
    assert no_show["enabled"] and no_show["points"] == no_show["default_points"] > 0
    assert next(r for r in kb["rules"] if r["id"] == "vip_spots")["points"] is None
    low = next(p for p in kb["parameters"] if p["name"] == "low_trust")
    assert low["value"] == low["default"] == 50

    changed = api.put(
        "/api/admin/knowledge",
        json={
            "parameters": {"low_trust": 70},
            "points": {"no_show": 25},
            "disabled": ["one_active_booking"],
        },
        headers=ADMIN,
    ).json()
    rules = {r["id"]: r for r in changed["rules"]}
    assert rules["no_show"]["points"] == 25
    assert "25" in rules["no_show"]["formula"]
    assert not rules["one_active_booking"]["enabled"]
    assert next(p for p in changed["parameters"] if p["name"] == "low_trust")["value"] == 70
    # Without the rule a second live booking is allowed.
    assert book(api, start=1, end=2).status_code == 201
    assert book(api, spot=5, start=3, end=4).status_code == 201

    for bad in (
        {"parameters": {"low_trust": 500}},
        {"points": {"vip_spots": 5}},  # not a trust rule
        {"points": {"no_show": 99}},
        {"disabled": ["nope"]},
    ):
        response = api.put("/api/admin/knowledge", json=bad, headers=ADMIN)
        assert_error(response, 422, "errors.validation")

    back = api.put("/api/admin/knowledge", json={}, headers=ADMIN).json()
    assert all(r["enabled"] for r in back["rules"])


def test_a_check_in_by_the_driver_is_no_admin_operation(api, clock):
    booking = book(api, start=0.2).json()
    clock.advance(10)
    assert check_in(api, booking["id"]).status_code == 200
    lines = api.get("/api/admin/audit", params={"booking_id": booking["id"]}, headers=ADMIN).json()
    assert "admin_check_in" not in {line["kind"] for line in lines}
    assert "check_in" in {line["kind"] for line in lines}
