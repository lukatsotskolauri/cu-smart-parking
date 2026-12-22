from datetime import datetime, timedelta
from itertools import product
from random import Random

import pytest

from app.ai.csp import ParkingSpot, Request, ZoneBalancer, solve
from app.ai.csp.solver import Stats, can_all_differ
from app.core.clock import TBILISI
from app.models import SpotType, UserRole
from tests.conftest import add_users, auth
from tests.test_search import insert_layout, layout  # noqa: F401 (fixture)

NINE = datetime(2026, 10, 7, 9, 0, tzinfo=TBILISI)
LIMIT = 0.9
#: Written down again on purpose, instead of asking the rules that the solver uses.
RIGHTS = {
    UserRole.STUDENT: {"regular", "ev"},
    UserRole.STAFF: {"regular", "ev", "staff", "vip"},
    UserRole.DISABLED: {"regular", "ev", "disabled"},
    UserRole.ADMIN: {"regular", "ev"},
}

# --- the solver ---


def in_order(_, domain, __):
    return sorted(domain)


def random_problem(rng):
    names = "abcde"[: rng.randint(2, 5)]
    domains = {x: rng.sample(range(5), rng.randint(1, 3)) for x in names}
    neighbours = {x: set() for x in names}
    for x, y in product(names, names):
        if x < y and rng.random() < 0.7:
            neighbours[x].add(y)
            neighbours[y].add(x)
    return domains, neighbours


def test_solver_agrees_with_trying_everything():
    rng = Random(1)
    solvable = 0
    for _ in range(500):
        domains, neighbours = random_problem(rng)
        names = list(domains)
        # Ranks a, b, c, … make the first solution in lexicographic order the best one.
        expected = next(
            (
                dict(zip(names, values, strict=True))
                for values in product(*(sorted(domains[x]) for x in names))
                if all(
                    values[names.index(x)] != values[names.index(y)]
                    for x in names
                    for y in neighbours[x]
                )
            ),
            None,
        )
        by_rank = solve(domains, neighbours, in_order, rank=lambda x: (x,))
        assert by_rank == expected
        by_mrv = solve(domains, neighbours, in_order)
        assert (by_mrv is None) == (expected is None)
        if by_mrv:
            solvable += 1
            assert all(by_mrv[x] in domains[x] for x in names)
            assert all(by_mrv[x] != by_mrv[y] for x in names for y in neighbours[x])
    assert 100 < solvable < 450


def test_mrv_and_forward_checking_avoid_dead_ends():
    """In alphabetical order this would need many steps; the variable with one value goes first."""
    domains = {"a": range(9), "b": range(9), "z": [0]}
    neighbours = {x: set(domains) - {x} for x in domains}
    stats = Stats()
    assert solve(domains, neighbours, in_order, stats=stats) == {"z": 0, "a": 1, "b": 2}
    assert (stats.nodes, stats.backtracks) == (3, 0)


def test_too_many_cars_for_equal_spots_is_proven_quickly():
    cars = range(20)
    stats = Stats()
    everybody = {c: set(cars) - {c} for c in cars}
    assert solve({c: range(19) for c in cars}, everybody, in_order, stats=stats) is None
    assert stats.nodes < 50 and stats.gave_up == 0
    assert not can_all_differ({c: range(19) for c in cars})
    assert can_all_differ({c: range(20) for c in cars})


def test_solver_gives_up_at_the_node_limit():
    cars = range(20)
    stats = Stats()
    everybody = {c: set(cars) - {c} for c in cars}
    assert solve({c: cars for c in cars}, everybody, in_order, stats=stats, max_nodes=5) is None
    assert stats.gave_up == 1


# --- balancing ---


def make_spots(per_zone=10, zones="ABC", lots=None):
    """``lots``: zone -> lot code; without it the parking has no lots."""
    types = [SpotType.DISABLED, SpotType.STAFF, SpotType.EV]
    return [
        ParkingSpot(
            id=z * per_zone + n + 1,
            code=f"{zone}-{n + 1:03d}",
            type=types[n] if n < 3 else SpotType.REGULAR,
            zone=zone,
            distance_m=100 * z + n,
            lot=(lots or {}).get(zone, ""),
        )
        for z, zone in enumerate(zones)
        for n in range(per_zone)
    ]


def make_request(name, zone="A", role=UserRole.STUDENT, trust=100, start=0.0, hours=2.0, peak=True):
    begin = NINE + timedelta(hours=start)
    return Request(name, role, trust, begin, begin + timedelta(hours=hours), zone, peak)


def plan_for(requests, spots, taken=()):
    """``taken``: ids of spots that are not free at all."""
    free = {r.period: [s.id for s in spots if s.id not in taken] for r in requests}
    balancer = ZoneBalancer(requests, spots, free, lambda a, b: abs(ord(a) - ord(b)), LIMIT)
    return balancer.solve(), free


def assert_valid(requests, spots, free, plan):
    """Checks all hard constraints without using the code of the solver."""
    given = [(r, plan.spots[r.id]) for r in requests if r.id in plan.spots]
    for request, spot in given:
        assert spot.type in RIGHTS[request.role]
        assert spot.id in free[request.period]
    for i, (a, spot_a) in enumerate(given):
        for b, spot_b in given[i + 1 :]:
            if a.start < b.end and b.start < a.end:
                assert spot_a != spot_b

    def load(zone, period, placed):
        here = {s.id for s in spots if s.zone == zone}
        used = here - set(free[period])
        used |= {
            s.id for r, s in placed if s.id in here and r.start < period[1] and period[0] < r.end
        }
        return len(used) / len(here)

    for request, spot in given:
        if load(spot.zone, request.period, given) <= LIMIT:
            continue
        rest = [(r, s) for r, s in given if r != request]
        for other in spots:
            is_possible = (
                other.zone != spot.zone
                and other.type in RIGHTS[request.role]
                and other.id in free[request.period]
                and not any(
                    s == other and r.start < request.end and request.start < r.end for r, s in rest
                )
            )
            if is_possible:
                placed = [*rest, (request, other)]
                affected = [p for p in free if p[0] < request.end and request.start < p[1]]
                assert any(load(other.zone, p, placed) > LIMIT for p in affected)


@pytest.mark.parametrize("seed", range(60))
def test_no_plan_breaks_a_constraint(seed):
    """Random batches, from almost empty to hopelessly overbooked."""
    rng = Random(seed)
    spots = make_spots()
    taken = set(rng.sample([s.id for s in spots], rng.choice((0, 10, 20, 26))))
    requests = [
        make_request(
            f"R{n}",
            zone=rng.choice(("A", "A", "B", "C", None)),
            role=rng.choice((UserRole.STUDENT, UserRole.STUDENT, *UserRole)),
            trust=rng.randint(0, 150),
            start=rng.choice((0, 0.5, 1, 3)),
            hours=rng.choice((1, 2)),
            peak=rng.random() < 0.8,
        )
        for n in range(rng.randint(1, 35))
    ]
    plan, free = plan_for(requests, spots, taken)
    assert_valid(requests, spots, free, plan)
    assert plan.stats.gave_up == 0


@pytest.mark.parametrize("seed", range(20))
def test_as_many_requests_as_possible_get_a_spot(seed):
    rng = Random(seed)
    spots = make_spots(per_zone=4, zones="AB")
    taken = set(rng.sample(range(1, 9), 4))
    requests = [
        make_request(f"R{n}", role=rng.choice(list(UserRole)), trust=rng.randint(0, 150))
        for n in range(6)
    ]
    plan, _ = plan_for(requests, spots, taken)
    left = [s for s in spots if s.id not in taken]
    most = 0
    for choice in product([None, *left], repeat=len(requests)):
        given = [(r, s) for r, s in zip(requests, choice, strict=True) if s]
        if len({s.id for _, s in given}) == len(given):
            if all(s.type in RIGHTS[r.role] for r, s in given):
                most = max(most, len(given))
    assert len(plan.spots) == most


def test_wishes_are_granted_when_there_is_space():
    requests = [make_request("a", "B"), make_request("b", "C"), make_request("c", None)]
    plan, _ = plan_for(requests, make_spots())
    # The EV spot is the closest one that students may use.
    assert [plan.spots[r.id].code for r in requests] == ["B-003", "C-003", "A-003"]
    assert plan.contested_zones == ()


def test_reserved_spots_are_used_first_by_those_who_may():
    requests = [make_request("a", role=UserRole.STAFF), make_request("b", role=UserRole.DISABLED)]
    plan, _ = plan_for(requests, make_spots())
    assert [plan.spots[r].code for r in "ab"] == ["A-002", "A-001"]


def test_a_popular_zone_stops_at_the_limit():
    taken = {1, 2, 4, 5, 6, 7}  # 6 of 10 spots in zone A
    requests = [make_request(f"R{n}") for n in range(4)]
    plan, _ = plan_for(requests, make_spots(), taken)
    zones = [plan.spots[r.id].zone for r in requests]
    assert sorted(zones) == ["A", "A", "A", "B"]
    assert (plan.load_before["A"], plan.load_after["A"]) == (0.6, 0.9)
    assert len(plan.moved_for_balance) == 1


def test_a_full_lot_sends_drivers_to_another_lot():
    """Zone A has room, but its lot X (A and B) would go above the limit: one driver goes to
    lot Y, although zone B is nearer."""
    spots = make_spots(lots={"A": "X", "B": "X", "C": "Y"})
    taken = {s.id for s in spots if s.zone == "B"} | {1, 2, 4, 5, 6}  # A 5 of 10, B full
    requests = [make_request(f"R{n}") for n in range(4)]
    plan, free = plan_for(requests, spots, taken)
    assert sorted(plan.spots[r.id].zone for r in requests) == ["A", "A", "A", "C"]
    assert plan.lot_load_before == {"X": 0.75, "Y": 0.0}
    assert plan.lot_load_after == {"X": 0.9, "Y": 0.1}
    assert plan.load_after["A"] == 0.8  # the section alone would have taken all four
    assert len(plan.moved_for_balance) == 1
    assert_valid(requests, spots, free, plan)
    without_lots, _ = plan_for(requests, make_spots(), taken)
    assert sorted(without_lots.spots[r.id].zone for r in requests) == ["A"] * 4


def test_sections_of_a_lot_are_balanced_too():
    spots = make_spots(lots={"A": "X", "B": "X", "C": "Y"})
    taken = {1, 2, 4, 5, 6, 7}  # A 6 of 10
    requests = [make_request(f"R{n}") for n in range(4)]
    plan, _ = plan_for(requests, spots, taken)
    assert sorted(plan.spots[r.id].zone for r in requests) == ["A", "A", "A", "B"]
    assert plan.lot_load_after["X"] == 0.5


def test_the_limit_never_costs_anybody_a_spot():
    """If all other zones are full, a zone may go above the limit."""
    spots = make_spots()
    taken = {s.id for s in spots if s.zone != "A"} | {1, 2}
    requests = [make_request(f"R{n}") for n in range(8)]
    plan, free = plan_for(requests, spots, taken)
    assert len(plan.spots) == 8 and plan.load_after["A"] == 1
    assert_valid(requests, spots, free, plan)


def test_higher_trust_picks_first_in_a_contested_zone_at_peak():
    trust = [60, 150, 90, 120, 30]
    taken = {1, 2, 3, 4, 5, 6}  # room for 3 of the 5 up to the limit
    requests = [make_request(f"R{t}", trust=t) for t in trust]
    plan, _ = plan_for(requests, make_spots(), taken)
    assert plan.contested_zones == ("A",)
    by_trust = [plan.spots[f"R{t}"].code for t in sorted(trust, reverse=True)]
    assert by_trust == ["A-007", "A-008", "A-009", "B-003", "B-004"]


def test_trust_decides_who_waits_only_at_peak():
    spots = make_spots(per_zone=4, zones="A")
    names = {}
    for peak in (True, False):
        requests = [make_request(f"R{t}", trust=t, peak=peak) for t in (10, 150, 80)]
        plan, _ = plan_for(requests, spots)  # students may use 2 of the 4 spots
        names[peak] = set(plan.spots)
    assert names == {True: {"R150", "R80"}, False: {"R10", "R150"}}


def test_back_to_back_requests_share_a_spot():
    spots = make_spots(per_zone=4, zones="A")
    requests = [make_request(f"R{n}", start=n, hours=1) for n in range(3)]
    plan, _ = plan_for(requests, spots)
    assert {s.code for s in plan.spots.values()} == {"A-003"}


# --- API ---


@pytest.fixture
def lot(db, layout):  # noqa: F811
    insert_layout(db, layout)
    add_users(db)


def test_assign(api, lot, layout, clock):  # noqa: F811
    requests = api.get("/api/csp/sample-requests", params={"count": 30}).json()
    assert requests == api.get("/api/csp/sample-requests", params={"count": 30}).json()
    # A real booking has to be respected.
    booked = {"spot_id": 3, "start": requests[0]["start"], "end": requests[0]["end"]}
    api.post("/api/bookings", json=booked, headers=auth(1))

    body = api.post("/api/csp/assign", json={"requests": requests}).json()
    assert [a["request_id"] for a in body["assignments"]] == [r["id"] for r in requests]
    types = {s["id"]: s["type"] for s in layout.spots}
    used = [a["spot_id"] for a in body["assignments"]]
    assert None not in used and 3 not in used and body["is_proven"]
    for request, assigned in zip(requests, body["assignments"], strict=True):
        assert types[assigned["spot_id"]] in RIGHTS[request["role"]]
        assert assigned["zone"] == request["preferred_zone"] or request["preferred_zone"] is None
        assert set(assigned["explanation"]) == {"ka", "en"}
    assert [z["zone"] for z in body["zones"]] == ["C1", "NE1", "NE2", "W1", "W2"]
    assert [lot["zone"] for lot in body["lots"]] == ["C", "NE", "W"]
    assert all(lot["after"] >= lot["before"] for lot in body["lots"])
    assert sum(z["after"] for z in body["zones"]) > sum(z["before"] for z in body["zones"])
    assert "30 of 30 requests got a spot" in body["explanation"]["en"]
    assert "30" in body["explanation"]["ka"]


def test_assign_rejects_bad_requests(api, lot, clock):
    start = clock.now()
    good = {"id": "a", "start": start.isoformat(), "end": (start + timedelta(hours=1)).isoformat()}

    def error(*requests):
        response = api.post("/api/csp/assign", json={"requests": list(requests)})
        return response.status_code, response.json()["detail"]

    assert error({**good, "end": good["start"]}) == (422, "errors.end_before_start")
    assert error({**good, "preferred_zone": "X"}) == (404, "errors.zone_not_found")
    assert error(good, good) == (422, "errors.validation")
    assert error() == (422, "errors.validation")
