"""POST /api/nlp/parse-booking: a typed request, priced and with a free spot to confirm."""

from datetime import date, time

import pytest

from app.ai.nlp.llm import LlmFields
from app.core.config import get_settings
from app.services import nlp_booking
from tests.conftest import auth

pytestmark = pytest.mark.usefixtures("parking")


def ask(api, text, user=1):
    headers = auth(user) if user else {}
    return api.post("/api/nlp/parse-booking", json={"text": text}, headers=headers)


def test_a_complete_request_is_priced_and_gets_a_spot(api):
    # The clock is at Wednesday 7 October, 09:00.
    body = ask(api, "ხვალ 11-ზე 2 საათით მინდა ადგილი").json()
    assert (body["language"], body["intent"], body["source"]) == ("ka", "book", "rules")
    assert body["fields"] == {
        "date": "2026-10-08",
        "start_time": "11:00",
        "duration_minutes": 120,
        "zone_preference": None,
        "lot": None,
        "spot_type": None,
    }
    assert (body["start"], body["end"]) == (
        "2026-10-08T11:00:00+04:00",
        "2026-10-08T13:00:00+04:00",
    )
    assert body["missing"] == [] and body["confidence"] == 1.0
    assert float(body["price"]) > 0 and body["price"] == body["cost"]["total"]
    assert body["suggestion"]["spot_code"] == "A-001"
    assert body["suggestion"]["prepay"] is False
    assert body["problem"] is None
    assert "A-001" in body["explanation"]["en"] and "A-001" in body["explanation"]["ka"]


def test_the_suggestion_can_be_booked(api):
    body = ask(api, "tomorrow at 11 for 2 hours").json()
    booking = {"spot_id": body["suggestion"]["spot_id"], "start": body["start"], "end": body["end"]}
    response = api.post("/api/bookings", json=booking, headers=auth(1))
    assert response.status_code == 201
    # The spot is now taken then: the next request gets another one.
    assert (
        ask(api, "tomorrow at 11 for 2 hours", user=2).json()["suggestion"]["spot_code"] == "A-005"
    )


def test_missing_fields_are_asked_for(api):
    body = ask(api, "ხვალ 11-ზე").json()
    assert body["missing"] == ["duration"]
    assert body["start"] is None and body["suggestion"] is None and body["price"] is None
    # The follow-up answer is sent together with the first text.
    assert ask(api, "ხვალ 11-ზე 2 საათით").json()["missing"] == []


def test_a_price_question_is_answered_with_the_tariffs(api):
    body = ask(api, "how much for 2 hours?", user=None).json()
    assert body["intent"] == "price" and body["suggestion"] is None
    quote = api.get(
        "/api/bookings/quote",
        params={"spot_id": 1, "start": body["start"], "end": body["end"]},
    ).json()
    assert body["price"] == quote["cost"]["total"]
    assert f"{body['price']} ₾" in body["explanation"]["en"]
    assert body["start"].startswith("2026-10-07T09:00")


def test_vip_price_and_vip_booking(api):
    vip = ask(api, "რა ღირს VIP ადგილი 2 საათით?").json()
    regular = ask(api, "რა ღირს 2 საათი?").json()
    assert vip["fields"]["spot_type"] == "vip"
    assert float(vip["price"]) >= float(regular["price"])
    # The test parking has no VIP spot.
    assert (
        ask(api, "VIP spot tomorrow at 10 for 2 hours").json()["problem"] == "errors.no_free_spot"
    )


@pytest.mark.parametrize(
    ("text", "zones", "unknown"),
    [
        ("tomorrow at 10 for 1 hour in zone A", ["A"], None),
        ("tomorrow at 10 for 1 hour in the west lot", ["A"], None),
        ("ხვალ 10-ზე 1 საათით W ზონაში", ["A"], None),  # the letter of the lot
        ("ორშაბათს 14:30-ზე 1 საათით, B ზონაში", [], "B"),
    ],
)
def test_zones(api, text, zones, unknown):
    body = ask(api, text).json()
    assert (body["zones"], body["unknown_zone"]) == (zones, unknown)
    if unknown:
        assert f"section {unknown}" in body["explanation"]["en"]
        assert body["suggestion"] is not None  # any section will do


def test_problems_are_reported_not_raised(api):
    assert ask(api, "today at 8am for an hour").json()["problem"] == "errors.start_in_past"
    body = ask(api, "tomorrow at 9 for 8 hours").json()
    assert (body["problem"], body["problem_params"]) == ("errors.max_duration", {"hours": 6})
    # A student may not book a staff spot.
    assert ask(api, "staff spot tomorrow at 10 for an hour").json()["problem"] == (
        "errors.spot_type_not_allowed"
    )


def test_anybody_may_ask(api):
    body = ask(api, "tomorrow at 11 for 2 hours", user=None).json()
    assert body["suggestion"]["spot_code"] == "A-001"


def test_bad_requests(api):
    assert api.post("/api/nlp/parse-booking", json={"text": ""}).status_code == 422
    assert api.post("/api/nlp/parse-booking", json={"text": "x" * 301}).status_code == 422


def test_the_llm_fallback_is_off_by_default(api, monkeypatch):
    called = []
    monkeypatch.setattr(nlp_booking, "ask_llm", lambda *args: called.append(args))
    assert ask(api, "blah blah").json()["source"] == "rules"
    assert called == []


def test_the_llm_fills_what_the_rules_missed(api, app, monkeypatch):
    settings = get_settings().model_copy(update={"nlp_llm_fallback": True})
    app.dependency_overrides[get_settings] = lambda: settings
    answer = LlmFields(date=date(2026, 10, 8), start_time=time(10), duration_minutes=90)
    monkeypatch.setattr(nlp_booking, "ask_llm", lambda text, today, model: answer)
    body = ask(api, "bitte morgen um zehn, anderthalb Stunden").json()
    assert body["source"] == "llm" and body["missing"] == []
    assert body["start"] == "2026-10-08T10:00:00+04:00" and body["fields"]["duration_minutes"] == 90
    assert "language model" in body["explanation"]["en"]
    # A confident parse does not ask.
    monkeypatch.setattr(nlp_booking, "ask_llm", lambda *a: pytest.fail("asked the LLM"))
    assert ask(api, "tomorrow at 11 for 2 hours").json()["source"] == "rules"


def test_without_the_package_the_llm_gives_no_answer(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_anthropic(name, *args, **kwargs):
        if name == "anthropic":
            raise ImportError(name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_anthropic)
    from app.ai.nlp.llm import ask_llm

    assert ask_llm("tomorrow", date(2026, 10, 8), "claude-opus-5-5") is None
