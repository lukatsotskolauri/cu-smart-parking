import re
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from itertools import combinations

import pytest

from app.core.clock import TBILISI
from app.datasources.mock.config import DEFAULT_CONFIG
from app.datasources.mock.generator import generate
from app.models import BookingStatus, EventType, GraphNodeType, SpotType, UserRole

#: One month is enough here; occupancy and prediction tests use the full three months.
ONE_MONTH = replace(DEFAULT_CONFIG, history_months=1)


@pytest.fixture(scope="module")
def data():
    return generate(ONE_MONTH)


@pytest.fixture(scope="module")
def full_data():
    """Occupancy and trust scores need the whole history."""
    return generate(DEFAULT_CONFIG)


def local_time(moment):
    return moment.astimezone(TBILISI).time()


def test_same_config_gives_identical_data():
    config = replace(DEFAULT_CONFIG, history_months=1)
    assert generate(config) == generate(config)
    assert generate(config) != generate(replace(config, random_seed=1))


def test_history_window():
    assert DEFAULT_CONFIG.history_start == date(2026, 9, 20)
    january = replace(DEFAULT_CONFIG, history_end=date(2027, 1, 31), history_months=2)
    assert january.history_start == date(2026, 11, 28)


def test_spots(data):
    assert [z["code"] for z in data.zones] == list("ABCDEF")
    assert len(data.spots) == sum(z["capacity"] for z in data.zones) == 500
    assert len({s["code"] for s in data.spots}) == 500
    assert len({z["entrance_distance_m"] for z in data.zones}) == 6
    for zone in data.zones:
        types = Counter(s["type"] for s in data.spots if s["zone_id"] == zone["id"])
        assert types[SpotType.DISABLED] / zone["capacity"] == pytest.approx(0.05, abs=0.01)
        assert types[SpotType.STAFF] / zone["capacity"] == pytest.approx(0.10, abs=0.01)
        assert types[SpotType.EV] >= 2


def test_every_graph_node_is_reachable(data):
    neighbours = defaultdict(list)
    for edge in data.graph_edges:
        assert edge["length_m"] > 0
        neighbours[edge["from_node_id"]].append(edge["to_node_id"])
        neighbours[edge["to_node_id"]].append(edge["from_node_id"])
    entrances = [n["id"] for n in data.graph_nodes if n["type"] == GraphNodeType.ENTRANCE]
    assert len(entrances) == 2
    seen, stack = {entrances[0]}, [entrances[0]]
    while stack:
        for node in neighbours[stack.pop()]:
            if node not in seen:
                seen.add(node)
                stack.append(node)
    assert len(seen) == len(data.graph_nodes)
    assert {n["spot_id"] for n in data.graph_nodes} - {None} == {s["id"] for s in data.spots}


def test_users(data):
    assert len(data.users) == DEFAULT_CONFIG.user_count
    assert {u["role"] for u in data.users} == set(UserRole)
    assert len({u["email"] for u in data.users}) == DEFAULT_CONFIG.user_count
    assert len({u["plate_number"] for u in data.users}) == DEFAULT_CONFIG.user_count
    assert all(re.fullmatch(r"[A-Z]{2}-\d{3}-[A-Z]{2}", u["plate_number"]) for u in data.users)


def test_students_have_two_to_four_lectures_every_weekday(data):
    per_day = Counter((lec["user_id"], lec["weekday"]) for lec in data.lectures)
    slots = {(lec["user_id"], lec["weekday"], lec["start_time"]) for lec in data.lectures}
    assert len(slots) == len(data.lectures)  # nobody is in two lectures at once
    for user in data.users:
        if user["role"] == UserRole.STUDENT:
            assert all(2 <= per_day[user["id"], weekday] <= 4 for weekday in range(5))


def test_rates(data):
    statuses = Counter(b["status"] for b in data.bookings)
    assert statuses[BookingStatus.NO_SHOW] / len(data.bookings) == pytest.approx(0.08, abs=0.01)
    events = Counter(e["type"] for e in data.events)
    assert events[EventType.ENTER] == events[EventType.EXIT]
    assert events[EventType.LEAVING_SOON] / events[EventType.EXIT] == pytest.approx(0.15, abs=0.01)
    assert any(e["user_id"] is None for e in data.events)


def test_arrivals_follow_lectures(data):
    """Almost everyone arrives before their first lecture that is not cancelled."""
    lectures = defaultdict(list)
    for lecture in data.lectures:
        lectures[lecture["user_id"], lecture["weekday"]].append(lecture)
    before = total = 0
    for booking in data.bookings:
        enter = booking["checked_in_at"]
        held = [
            lec["start_time"]
            for lec in lectures[booking["user_id"], booking["period"].lower.weekday()]
            if booking["period"].lower.date() not in lec["cancelled_dates"]
        ]
        if enter is None or not held:
            continue
        lead = enter.replace(hour=min(held).hour, minute=min(held).minute, second=0) - enter
        before += timedelta(0) <= lead <= timedelta(minutes=40)
        total += 1
    assert total > 1500
    assert before / total > 0.95


def test_punctuality_is_recorded(data):
    """Most drivers arrive within 5 minutes of the booked start; the deltas match the times."""
    arrivals, departures = [], []
    for booking in data.bookings:
        if booking["checked_in_at"] is None:
            assert booking["arrival_delta_minutes"] is None
            continue
        start, end = booking["period"].lower, booking["period"].upper
        arrival = (booking["checked_in_at"] - start).total_seconds() / 60
        departure = (booking["checked_out_at"] - end).total_seconds() / 60
        assert booking["arrival_delta_minutes"] == round(arrival)
        assert booking["departure_delta_minutes"] == round(departure)
        arrivals.append(booking["arrival_delta_minutes"])
        departures.append(booking["departure_delta_minutes"])
    on_time = sum(abs(m) <= 5 for m in arrivals) / len(arrivals)
    assert 0.6 < on_time < 0.85
    assert 0.1 < sum(m > 5 for m in arrivals) / len(arrivals) < 0.2
    assert 0 < sum(m > 5 for m in departures) / len(departures) < 0.15


def test_vip_spots_are_near_an_entrance(data):
    vip = [s for s in data.spots if s["type"] == SpotType.VIP]
    assert len(vip) == 25  # 5% of 500
    nearest = sorted(data.zones, key=lambda z: z["entrance_distance_m"])[:2]
    assert {s["zone_id"] for s in vip} == {z["id"] for z in nearest}
    members = {u["id"] for u in data.users if u["is_vip_member"]}
    assert 10 < len(members) < 40
    assert all(u["role"] != UserRole.ADMIN for u in data.users if u["is_vip_member"])


def test_every_booking_has_a_cost_and_is_paid(data):
    """Seeded bookings are settled: payments minus refunds equal the final cost."""
    vip_spots = {s["id"] for s in data.spots if s["type"] == SpotType.VIP}
    members = {u["id"] for u in data.users if u["is_vip_member"] or u["role"] == UserRole.STAFF}
    net = defaultdict(int)
    prepaid = set()
    for payment in data.payments:
        sign = 1 if payment["status"] == "simulated_paid" else -1
        net[payment["booking_id"]] += sign * payment["amount"]
        assert payment["amount"] > 0
        if payment["is_prepayment"]:
            prepaid.add(payment["booking_id"])
    for booking in data.bookings:
        assert booking["final_cost"] == net[booking["id"]]
        assert booking["cost_breakdown"]["total"] == str(booking["final_cost"])
        if booking["status"] == BookingStatus.CANCELLED:
            assert booking["final_cost"] == 0
        if booking["spot_id"] in vip_spots and booking["user_id"] not in members:
            assert booking["id"] in prepaid
    assert {b["status"] for b in data.bookings if b["final_cost"] == 3} >= {BookingStatus.NO_SHOW}


def test_leaving_soon_is_10_to_20_minutes_before_exit(data):
    waiting = {}
    for event in data.events:
        if event["type"] == EventType.LEAVING_SOON:
            waiting[event["spot_id"]] = event["timestamp"]
        elif event["type"] == EventType.EXIT and event["spot_id"] in waiting:
            notice = event["timestamp"] - waiting.pop(event["spot_id"])
            assert timedelta(minutes=10) <= notice <= timedelta(minutes=20)
    assert not waiting


def test_one_car_per_spot(data):
    """On every spot, movements alternate enter, (leaving_soon), exit."""
    occupied = set()
    for event in data.events:
        spot = event["spot_id"]
        if event["type"] == EventType.ENTER:
            assert spot not in occupied
            occupied.add(spot)
        elif event["type"] == EventType.LEAVING_SOON:
            assert spot in occupied
        elif event["type"] == EventType.EXIT:
            occupied.remove(spot)
    assert not occupied


def test_a_spot_is_only_reused_after_it_was_released(data):
    """Overlapping bookings never coexisted, so the DB constraint would have allowed them."""
    released = {
        e["meta"]["booking_id"]: e["timestamp"]
        for e in data.events
        if e["type"] in (EventType.CANCEL, EventType.NO_SHOW, EventType.EXIT)
        and "booking_id" in e["meta"]
    }
    by_spot = defaultdict(list)
    for booking in data.bookings:
        by_spot[booking["spot_id"]].append(booking)
        assert booking["created_at"] < booking["period"].lower
    reused = 0
    for bookings in by_spot.values():
        for a, b in combinations(bookings, 2):
            if a["period"].lower < b["period"].upper and b["period"].lower < a["period"].upper:
                first, second = sorted((a, b), key=lambda x: released[x["id"]])
                assert released[first["id"]] <= second["created_at"]
                reused += 1
    assert reused > 0


def test_morning_peak_and_quiet_days_off(data):
    days = [
        ONE_MONTH.history_start + timedelta(days=i)
        for i in range((ONE_MONTH.history_end - ONE_MONTH.history_start).days)
    ]
    off = {d for d in days if d.weekday() >= 5 or d in DEFAULT_CONFIG.holidays}
    enters = [e["timestamp"] for e in data.events if e["type"] == EventType.ENTER]
    workday = [t for t in enters if t.date() not in off]
    morning = [t for t in workday if time(8, 30) <= local_time(t) <= time(10, 30)]
    assert len(morning) / len(workday) > 0.6

    day_off_average = (len(enters) - len(workday)) / len(off)
    workday_average = len(workday) / (len(days) - len(off))
    assert day_off_average < workday_average * 0.15


def test_weekday_peak_fills_near_zones_first(full_data):
    data = full_data
    """Peak occupancy is 85-95% overall, highest near the entrances and 60-70% far away."""
    capacity = {z["id"]: z["capacity"] for z in data.zones}
    zone_of = {s["id"]: s["zone_id"] for s in data.spots}
    parked_by_day = defaultdict(Counter)
    for event in data.events:
        day = event["timestamp"].date()
        if day.weekday() >= 5 or day in DEFAULT_CONFIG.holidays:
            continue
        if local_time(event["timestamp"]) <= time(10, 30):
            change = {EventType.ENTER: 1, EventType.EXIT: -1}.get(event["type"], 0)
            parked_by_day[day][zone_of[event["spot_id"]]] += change

    daily = [parked.total() / sum(capacity.values()) for parked in parked_by_day.values()]
    assert 0.85 <= sum(daily) / len(daily) <= 0.95
    assert min(daily) > 0.80
    assert max(daily) < 0.97

    nearest, *_, farthest = sorted(data.zones, key=lambda z: z["entrance_distance_m"])
    average = {
        zone: sum(parked[zone] for parked in parked_by_day.values()) / len(daily) / capacity[zone]
        for zone in capacity
    }
    assert average[nearest["id"]] >= 0.94
    assert 0.60 <= average[farthest["id"]] <= 0.72
    assert min(average, key=average.get) == farthest["id"]


def test_demo_starts_on_the_last_workday():
    assert DEFAULT_CONFIG.demo_start == datetime(2026, 12, 18, 9, 45, tzinfo=TBILISI)
    holiday = replace(DEFAULT_CONFIG, holidays=(date(2026, 12, 18),))
    assert holiday.demo_start.date() == date(2026, 12, 17)


def test_trust_scores_follow_the_history(full_data):
    data = full_data
    scores = [u["trust_score"] for u in data.users]
    assert min(scores) >= 0 and max(scores) == 150
    assert len(set(scores)) > 30
    assert 5 < sum(s < 50 for s in scores) < 60  # some drivers are restricted in peak hours
    no_shows = Counter(b["user_id"] for b in data.bookings if b["status"] == BookingStatus.NO_SHOW)
    worst = [user for user, _ in no_shows.most_common(50)]
    average = sum(scores) / len(scores)
    assert sum(u["trust_score"] for u in data.users if u["id"] in worst) / 50 < average - 30
