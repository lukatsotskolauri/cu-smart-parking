"""Tariffs, simulated payments and punctuality through the API, on the test database.

The clock stands at Wednesday 09:00 (peak band, regular 2.00/h with 15 free minutes).
"""

import pytest
from sqlalchemy import select

from app.models import Payment, PaymentStatus, Spot, SpotType
from tests.conftest import auth
from tests.test_bookings_api import act, assert_error, at, book, cancel, check_in, mine, run_jobs

pytestmark = pytest.mark.usefixtures("parking")
__all__ = ["run_jobs"]  # a fixture


def quote(api, spot=1, start=1.0, end=3.0):
    return api.get(
        "/api/bookings/quote", params={"spot_id": spot, "start": at(start), "end": at(end)}
    )


def test_quote_before_booking(api):
    body = quote(api).json()  # 10:00-12:00, no login needed
    assert body["spot_type"] == "regular"
    assert body["cost"]["total"] == "3.50"
    assert body["cost"]["lines"][0]["band"] == "peak"
    assert_error(quote(api, end=0.5), 422, "errors.end_before_start")
    assert_error(quote(api, spot=999), 404, "errors.spot_not_found")


def test_a_live_booking_shows_its_estimate(api):
    created = book(api).json()
    assert created["estimated_cost"]["total"] == "3.50"
    assert (created["final_cost"], created["paid"], created["due"]) == (None, "0.00", "3.50")


def test_paying_before_the_check_in(api, clock):
    booking = book(api, start=0, end=2).json()
    paid = act(api, booking["id"], "pay").json()
    assert paid["payment"]["is_prepayment"] is True
    assert (paid["booking"]["paid"], paid["booking"]["due"]) == (booking["due"], "0.00")
    assert_error(act(api, booking["id"], "pay"), 409, "errors.nothing_to_pay")

    # A longer booking costs more; only the difference is still to pay.
    api.post(f"/api/bookings/{booking['id']}/extend", json={"minutes": 60}, headers=auth(1))
    (longer,) = mine(api)
    difference = float(longer["estimated_cost"]["total"]) - float(paid["booking"]["paid"])
    assert float(longer["due"]) == difference > 0

    # Nothing is due while the car is parked.
    assert check_in(api, booking["id"]).json()["due"] == "0.00"
    assert_error(act(api, booking["id"], "pay"), 409, "errors.nothing_to_pay")


def test_arrival_departure_cost_and_payment(api, clock):
    booking = book(api, start=0, end=1).json()  # 09:00-10:00
    clock.advance(12)
    arrived = check_in(api, booking["id"]).json()
    assert arrived["arrival"] == {"minutes": 12, "verdict": "late"}
    assert arrived["departure"] is None

    clock.advance(78)  # 10:30, half an hour after the booked end
    done = act(api, booking["id"], "check-out").json()
    assert done["departure"] == {"minutes": 30, "verdict": "overstayed"}
    cost = done["final_cost"]
    # 09:12-10:30: free until 09:27, units at 09:27..09:57 (3), overtime at 10:12 and 10:27...
    assert [(line["units"], line["overtime"]) for line in cost["lines"]] == [(3, False), (2, True)]
    assert cost["overtime_fee"] == "0.50"
    assert (done["due"], done["estimated_cost"]) == (cost["total"], None)

    paid = act(api, booking["id"], "pay").json()
    assert paid["payment"]["status"] == "simulated_paid"
    assert paid["payment"]["amount"] == cost["total"]
    assert (paid["booking"]["due"], paid["booking"]["paid"]) == ("0.00", cost["total"])
    assert_error(act(api, booking["id"], "pay"), 409, "errors.nothing_to_pay")
    assert mine(api)[0]["payments"] == [paid["payment"]]


@pytest.mark.parametrize(
    ("minutes", "verdict"), [(-10, "early"), (-5, "on_time"), (0, "on_time"), (5, "on_time")]
)
def test_arrival_verdicts(api, clock, minutes, verdict):
    booking = book(api, start=1, end=2).json()
    clock.advance(60 + minutes)
    assert check_in(api, booking["id"]).json()["arrival"] == {
        "minutes": minutes,
        "verdict": verdict,
    }


def test_leaving_early(api, clock):
    booking = book(api, start=0, end=2).json()
    check_in(api, booking["id"])
    clock.advance(60)
    assert act(api, booking["id"], "check-out").json()["departure"] == {
        "minutes": -60,
        "verdict": "left_early",
    }


def test_no_show_fee(api, clock, run_jobs):
    booking = book(api, start=0, end=1).json()
    clock.advance(15)
    run_jobs()
    (after,) = mine(api)
    assert (after["status"], after["final_cost"]["no_show_fee"], after["due"]) == (
        "no_show",
        "3.00",
        "3.00",
    )
    assert act(api, booking["id"], "pay").json()["booking"]["due"] == "0.00"


def test_prepayment_is_refunded_when_cancelled(api, db):
    body = {"spot_id": 1, "start": at(1), "end": at(3), "prepay": True}
    booking = api.post("/api/bookings", json=body, headers=auth(1)).json()
    assert booking["paid"] == "3.50"
    assert booking["payments"][0]["is_prepayment"] is True
    cancelled = cancel(api, booking["id"]).json()
    assert (cancelled["final_cost"]["total"], cancelled["paid"], cancelled["due"]) == (
        "0.00",
        "0.00",
        "0.00",
    )
    statuses = db.scalars(select(Payment.status).order_by(Payment.id)).all()
    assert statuses == [PaymentStatus.SIMULATED_PAID, PaymentStatus.SIMULATED_REFUNDED]


def test_prepayment_counts_at_check_out(api, clock):
    body = {"spot_id": 1, "start": at(0), "end": at(2), "prepay": True}
    booking = api.post("/api/bookings", json=body, headers=auth(1)).json()
    check_in(api, booking["id"])
    clock.advance(150)  # stays 30 minutes longer than booked
    done = act(api, booking["id"], "check-out").json()
    assert done["paid"] == "3.50"
    assert float(done["due"]) == float(done["final_cost"]["total"]) - 3.5 > 0


def test_the_card_is_never_sent(api, clock):
    """The payment endpoint takes no body: card fields stay in the browser."""
    booking = book(api, start=0, end=1).json()
    clock.advance(15)
    response = api.post(
        f"/api/bookings/{booking['id']}/pay",
        json={"card_number": "4242424242424242"},
        headers=auth(1),
    )
    assert response.status_code == 200
    assert "4242" not in response.text


# --- tariffs ---

NIGHT_AND_DAY = [
    {
        "weekdays": [0, 1, 2, 3, 4, 5, 6],
        "band": "day",
        "start_time": "08:00",
        "end_time": "20:00",
        "price_per_hour": "3.00",
    },
    {
        "weekdays": [0, 1, 2, 3, 4, 5, 6],
        "band": "night",
        "start_time": "20:00",
        "end_time": "08:00",
        "price_per_hour": "1.00",
        "free_minutes": 0,
    },
]


def test_tariffs_can_be_read_by_everybody(api):
    body = api.get("/api/tariffs").json()
    assert body["unit_minutes"] == 15
    assert {b["spot_type"] for b in body["bands"]} == {"regular", "vip"}
    peak = [b for b in body["bands"] if b["spot_type"] == "regular" and b["band"] == "peak"]
    assert peak[0]["price_per_hour"] == "2.00"


def test_only_admins_change_tariffs(api):
    url = "/api/tariffs/regular"
    assert_error(api.put(url, json=NIGHT_AND_DAY, headers=auth(1)), 403, "errors.admin_only")
    assert api.put(url, json=NIGHT_AND_DAY).status_code == 401


def test_admin_replaces_the_bands_of_a_type(api):
    url = "/api/tariffs/regular"
    response = api.put(url, json=NIGHT_AND_DAY, headers=auth(103))
    assert response.status_code == 200
    assert quote(api).json()["cost"]["total"] == "6.00"  # 2 hours at 3.00, no free minutes


def test_bands_must_cover_the_week(api):
    url = "/api/tariffs/regular"
    admin = auth(103)
    response = api.put(url, json=NIGHT_AND_DAY[:1], headers=admin)
    assert_error(response, 422, "errors.tariff_gap", weekday=0, time="00:00")
    overlap = [*NIGHT_AND_DAY, {**NIGHT_AND_DAY[0], "weekdays": [2]}]
    response = api.put(url, json=overlap, headers=admin)
    assert_error(response, 422, "errors.tariff_overlap", weekday=2, time="08:00")
    assert_error(api.put(url, json=[], headers=admin), 422, "errors.tariff_gap")
    assert api.get("/api/tariffs").json()["bands"][0]["band"] == "peak"  # unchanged


def test_without_bands_vip_spots_pay_the_regular_price(api, db):
    db.get(Spot, 5).type = SpotType.VIP
    db.commit()
    assert quote(api, spot=5).json()["cost"]["total"] == "10.00"
    assert api.put("/api/tariffs/vip", json=[], headers=auth(103)).status_code == 200
    assert quote(api, spot=5).json()["cost"]["total"] == "3.50"


# --- punctuality statistics ---


def test_punctuality_stats(api, clock, run_jobs):
    late = book(api, user=1, spot=1, start=0, end=1).json()
    on_time = book(api, user=2, spot=5, start=0, end=1).json()
    book(api, user=3, spot=4, start=0, end=1)  # never comes
    check_in(api, on_time["id"], user=2)
    clock.advance(12)
    check_in(api, late["id"], user=1)
    clock.advance(3)
    run_jobs()  # 09:15: user 3 is a no-show

    stats = api.get("/api/stats/punctuality").json()
    assert stats["day"] == "2026-10-07"
    assert (stats["arrivals"], stats["on_time"], stats["late_arrivals"], stats["early"]) == (
        2,
        1,
        1,
        0,
    )
    assert (stats["on_time_percent"], stats["average_lateness_minutes"]) == (50.0, 12.0)
    assert (stats["no_shows"], stats["tolerance_minutes"]) == (1, 5)
    other_day = api.get("/api/stats/punctuality", params={"day": "2026-10-06"}).json()
    assert (other_day["arrivals"], other_day["on_time_percent"]) == (0, None)
    (lot,) = stats["by_lot"]
    assert lot == {
        "lot": "W",
        "arrivals": 2,
        "on_time_percent": 50.0,
        "late_arrivals": 1,
        "no_shows": 1,
    }
    assert other_day["by_lot"] == [
        {"lot": "W", "arrivals": 0, "on_time_percent": None, "late_arrivals": 0, "no_shows": 0}
    ]
