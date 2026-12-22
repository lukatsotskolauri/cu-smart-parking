"""Leaving soon, the prediction endpoints and the history behind them."""

from datetime import datetime, timedelta

import pytest

from app.ai.probability.free_soon import ARRIVALS
from app.ai.probability.history import PHASES
from app.ai.probability.spot_hmm import STATES, SYMBOLS
from app.api.predict import ArrivalVerdict, LecturePhase
from app.core.clock import TBILISI
from app.models import EventType, Spot, SpotType
from app.services.history import load_history
from tests.conftest import auth
from tests.test_bookings_api import (
    act,
    assert_error,
    at,
    book,
    cancel,
    check_in,
    events,
    mine,
    spot_status,
)

pytestmark = pytest.mark.usefixtures("parking")


def leave_soon(api, booking, minutes=10, user=1):
    return act(api, booking, "leaving-soon", {"minutes": minutes}, user)


@pytest.fixture
def parked(api):
    """User 1 is on spot A-001 from 09:00 to 11:00; the clock stands at 09:00."""
    booking = book(api, start=0, end=2).json()["id"]
    assert check_in(api, booking).status_code == 200
    return booking


def chance(api, spot=1, hours=0.25, user=2):
    headers = auth(user) if user else {}
    params = {"spot_id": spot, "at": at(hours)}
    return api.get("/api/predict/chance", params=params, headers=headers)


# --- leaving soon ---


def test_leaving_soon_is_shown_to_everybody(api, db, clock, parked):
    clock.advance(60)
    answer = leave_soon(api, parked, 10)
    assert answer.status_code == 200
    assert answer.json()["leaving_at"] == at(1 + 1 / 6)
    assert spot_status(api) == "leaving_soon"
    (spot, *others) = api.get("/api/zones/1/spots").json()["spots"]
    assert spot["leaving_at"] == at(1 + 1 / 6)
    assert {s["leaving_at"] for s in others} == {None}
    (event,) = events(db, EventType.LEAVING_SOON)
    assert event.meta == {"booking_id": parked, "leaving_at": at(1 + 1 / 6)}


def test_pressing_again_corrects_the_time(api, db, clock, parked):
    leave_soon(api, parked, 5)
    clock.advance(2)
    assert leave_soon(api, parked, 20).json()["leaving_at"] == at(22 / 60)
    assert len(events(db, EventType.LEAVING_SOON)) == 1


def test_extending_takes_it_back(api, db, parked):
    leave_soon(api, parked)
    assert act(api, parked, "extend", {"minutes": 30}).json()["leaving_at"] is None
    assert spot_status(api) == "occupied"
    assert events(db, EventType.LEAVING_SOON) == []


def test_a_refused_extension_does_not_take_it_back(api, parked):
    assert book(api, user=2, start=2, end=3).status_code == 201
    leave_soon(api, parked)
    assert_error(act(api, parked, "extend", {"minutes": 30}), 409, "errors.extend_conflict")
    assert spot_status(api) == "leaving_soon"


def test_checking_out_frees_the_spot(api, clock, parked):
    leave_soon(api, parked)
    clock.advance(9)
    act(api, parked, "check-out")
    assert spot_status(api) == "free"
    assert mine(api)[0]["leaving_at"] is None


def test_leaving_soon_needs_a_parked_car_of_your_own(api):
    booking = book(api, start=0).json()["id"]
    assert_error(leave_soon(api, booking), 409, "errors.booking_wrong_status")
    check_in(api, booking)
    assert_error(leave_soon(api, booking, user=2), 404, "errors.booking_not_found")
    for minutes in (0, 7, 25):
        assert_error(leave_soon(api, booking, minutes), 422, "errors.validation")


# --- the chance ---


def test_chance(api, parked):
    free, taken = chance(api, spot=5).json(), chance(api, spot=1).json()
    assert 0 <= taken["probability"] <= 1 and 0 <= free["probability"] <= 1
    assert free["at"] == at(0.25)
    assert "free now" in free["explanation"]["en"]
    assert "11:00" in taken["explanation"]["en"] and "11:00" in taken["explanation"]["ka"]
    leave_soon(api, parked, 5)
    assert "09:05" in chance(api, spot=1).json()["explanation"]["en"]


def test_chance_with_bookings(api):
    book(api, spot=1, start=0.1, end=2)
    other = chance(api).json()
    assert other["probability"] < 0.05
    assert "Somebody else" in other["explanation"]["en"]
    mine = chance(api, user=1).json()
    assert mine["probability"] == 1
    assert mine["explanation"]["en"] == "The spot is booked for you."


def test_chance_respects_the_type_of_the_spot(api):
    assert chance(api, spot=3).json()["probability"] == 0
    assert chance(api, spot=3, user=None).json()["probability"] == 0
    assert chance(api, spot=3, user=101).json()["probability"] > 0


def test_vip_spots_have_a_chance_with_prepayment(api, db):
    db.get(Spot, 5).type = SpotType.VIP
    db.commit()
    student = chance(api, spot=5).json()
    assert student["probability"] > 0
    assert "paid in advance" in student["explanation"]["en"]
    assert "წინასწარ" in student["explanation"]["ka"]
    staff = chance(api, spot=5, user=101).json()
    assert "paid in advance" not in staff["explanation"]["en"]
    assert "a VIP spot is taken" in staff["explanation"]["en"]


def test_the_arrival_of_the_parked_car_is_explained(api, parked):
    taken = chance(api, spot=1).json()["explanation"]
    assert "(it arrived on time)" in taken["en"] and "დროულად" in taken["ka"]


def test_chance_rejects_bad_requests(api):
    assert_error(chance(api, spot=99), 404, "errors.spot_not_found")
    assert_error(chance(api, hours=-1), 422, "errors.start_in_past")
    assert_error(chance(api, hours=3.1), 422, "errors.validation", fields="at")


# --- Bayes ---


def test_free_soon(api, parked):
    answer = api.get("/api/predict/free-soon", params={"zone": "A", "horizon": 30}).json()
    assert answer["horizon"] == 30
    assert answer["conditions"] == {
        "weekday": 2, "hour": 9, "lecture": "none", "leaving_soon": False, "zone": "A",
        "spot_type": "regular", "arrival": "on_time",
    }  # fmt: skip
    assert 0 <= answer["probability"] <= 1
    assert [e["feature"] for e in answer["evidence"]] == [
        "weekday", "hour", "lecture", "leaving_soon", "arrival", "zone", "spot_type"
    ]  # fmt: skip
    assert answer["zone_now"]["cars"] == 1
    assert answer["trained_until"] == "2026-10-07"


def test_free_soon_with_chosen_conditions(api):
    params = {"zone": "A", "weekday": 0, "hour": 13, "lecture": "0-15", "leaving_soon": True,
              "spot_type": "vip", "arrival": "late"}  # fmt: skip
    answer = api.get("/api/predict/free-soon", params=params).json()
    assert answer["conditions"] == params
    assert answer["horizon"] == 15 and answer["zone_now"] is None


@pytest.mark.parametrize(
    "params",
    [
        {"horizon": 20},
        {"weekday": 7},
        {"hour": 24},
        {"lecture": "soon"},
        {"spot_type": "gold"},
        {"arrival": "never"},
    ],
)
def test_free_soon_rejects_unknown_conditions(api, params):
    response = api.get("/api/predict/free-soon", params={"zone": "A", **params})
    assert_error(response, 422, "errors.validation")


def test_free_soon_in_an_unknown_zone(api):
    response = api.get("/api/predict/free-soon", params={"zone": "Z"})
    assert_error(response, 404, "errors.zone_not_found")


def test_api_and_model_know_the_same_lecture_phases():
    assert set(LecturePhase.__args__) == set(PHASES)
    assert set(ArrivalVerdict.__args__) == set(ARRIVALS)


def test_history_knows_spot_types_and_booked_starts(api, db, clock, parked):
    nine = datetime.fromisoformat(at(0))
    histories = {
        h.spot_id: h
        for h in load_history(db, nine - timedelta(hours=9), nine + timedelta(hours=15))
    }
    assert histories[2].spot_type == "disabled" and histories[1].spot_type == "regular"
    (visit,) = histories[1].visits
    assert visit.booking_start == datetime.fromisoformat(at(0))


# --- HMM ---


def test_hmm_of_a_day(api, clock, parked):
    clock.advance(30)
    leave_soon(api, parked)
    clock.advance(12)
    act(api, parked, "check-out")
    clock.advance(18)  # 10:00
    day = api.get("/api/predict/hmm", params={"spot_id": 1}).json()
    assert (day["states"], day["symbols"]) == (list(STATES), list(SYMBOLS))
    assert len(day["steps"]) == 24  # 08:00-10:00, and nothing of the future
    seen = {s["at"][11:16]: s["observation"] for s in day["steps"]}
    assert (seen["09:05"], seen["09:30"], seen["09:45"]) == ("nothing_new", "announced", "left")
    for row in [*day["transition"], *day["emission"], *(s["belief"] for s in day["steps"])]:
        assert sum(row) == pytest.approx(1)
    assert {s["viterbi"] for s in day["steps"]} <= set(STATES)


def test_hmm_rejects_bad_requests(api, clock):
    def ask(**params):
        return api.get("/api/predict/hmm", params=params)

    assert_error(ask(spot_id=99), 404, "errors.spot_not_found")
    assert_error(ask(spot_id=1, day="2026-10-08"), 422, "errors.validation", fields="day")
    clock.advance(-120)  # 07:00
    early = ask(spot_id=1).json()
    assert (early["steps"], early["accuracy"]) == ([], None)


# --- history ---


def test_a_booking_cancelled_before_the_loaded_days_is_not_active(api, db, clock):
    clock.advance(-3 * 24 * 60)
    booking = book(api, start=1).json()["id"]
    cancel(api, booking)
    midnight = datetime(2026, 10, 7, tzinfo=TBILISI)
    (history,) = load_history(db, midnight, midnight + timedelta(days=1), [1])
    (reservation,) = history.reservations
    assert reservation.closed_at is not None
    assert history.is_free_at(midnight + timedelta(hours=11))


def test_predictions_do_not_know_the_future(api, db, clock, parked):
    """After a jump back, the mock data contains what will happen."""
    before = chance(api).json()
    clock.advance(10)
    act(api, parked, "check-out")
    clock.advance(-10)
    assert chance(api).json() == before
