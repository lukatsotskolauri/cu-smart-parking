"""Search algorithms on small hand-built graphs and on the campus road network."""

import heapq
import random
from datetime import timedelta
from math import hypot

import pytest
from sqlalchemy import insert

from app.ai.search import (
    SEARCHES,
    Algorithm,
    Node,
    RoadGraph,
    driving_cost,
    straight_line_heuristic,
)
from app.ai.search.costs import PARKING_EFFORT_M, congestion
from app.core.config import get_settings
from app.datasources.mock import campus
from app.datasources.mock.config import DEFAULT_CONFIG
from app.datasources.mock.generator import MockDataset, _build_layout
from app.models import (
    Booking,
    CampusFeature,
    Event,
    EventType,
    GraphEdge,
    GraphNode,
    Lot,
    Spot,
    Zone,
)
from app.services.spot_search import load_graph
from tests.conftest import add_users, auth

BFS, DFS, GREEDY, ASTAR = Algorithm


def run(algorithm, graph, start, goals, zone_load=None, weight=0.0, road=0.0, walking=0.0):
    return SEARCHES[algorithm](
        graph,
        start,
        lambda node: node.id in goals,
        driving_cost(zone_load or {}, weight, road, walking),
        straight_line_heuristic(graph, goals, walking),
    )


@pytest.fixture
def small():
    r"""One spot (5) and two ways to it: a detour with 2 edges, and 3 short edges.

          2 (10, 30)
         /          \
        1 -- 3 -- 4 -- 5        x = 0, 10, 20, 30
    """
    nodes = [
        Node(1, "START", 0, 0),
        Node(2, "DETOUR", 10, 30),
        Node(3, "ROAD-1", 10, 0),
        Node(4, "ROAD-2", 20, 0),
        Node(5, "A-001", 30, 0, spot_id=50, zone="A"),
    ]
    segments = [(1, 2, 32), (2, 5, 37), (1, 3, 10), (3, 4, 10), (4, 5, 10)]
    return RoadGraph(nodes, segments)


def test_astar_finds_the_cheapest_path(small):
    result = run(ASTAR, small, 1, {5})
    assert result.path == [1, 3, 4, 5]
    assert (result.cost, result.distance_m, result.spot) == (30, 30, 50)


def test_bfs_finds_the_path_with_the_fewest_edges(small):
    result = run(BFS, small, 1, {5})
    assert result.path == [1, 2, 5]
    assert result.cost == 69
    assert result.expansion_order == [1, 2, 3, 5]


def test_dfs_follows_one_branch_to_its_end():
    nodes = [Node(n, str(n), n, 0) for n in range(1, 6)] + [Node(6, "A-001", 6, 0, spot_id=1)]
    # 1 leads to 2 -> 3 (dead end) and to 4 -> 6.
    graph = RoadGraph(nodes, [(1, 2, 1), (2, 3, 1), (1, 4, 3), (4, 6, 2), (4, 5, 1)])
    result = run(DFS, graph, 1, {6})
    assert result.expansion_order == [1, 2, 3, 4, 5, 6]
    assert result.path == [1, 4, 6]


def test_greedy_is_misled_by_the_straight_line():
    """Node 2 looks closer to the goal, but the road from there is long."""
    nodes = [Node(1, "S", 0, 0), Node(2, "near", 8, 0), Node(3, "far", 0, 5), Node(4, "G", 10, 0)]
    graph = RoadGraph(nodes, [(1, 2, 8), (2, 4, 50), (1, 3, 5), (3, 4, 12)])
    assert run(GREEDY, graph, 1, {4}).path == [1, 2, 4]
    assert run(ASTAR, graph, 1, {4}).path == [1, 3, 4]


@pytest.mark.parametrize("algorithm", Algorithm)
def test_common_interface(small, algorithm):
    result = run(algorithm, small, 1, {5})
    assert result.path[0] == result.expansion_order[0] == 1
    assert result.path[-1] == result.expansion_order[-1] == 5
    assert result.nodes_expanded == len(set(result.expansion_order))
    assert result.explanation.ka and result.explanation.en

    nowhere = run(algorithm, small, 1, set())
    assert (nowhere.path, nowhere.spot, nowhere.nodes_expanded) == ([], None, 5)
    assert nowhere.explanation.ka and nowhere.explanation.en

    at_start = run(algorithm, small, 5, {5})
    assert (at_start.path, at_start.cost) == ([5], 0)


def test_congestion_sends_the_driver_to_a_quieter_zone():
    nodes = [
        Node(1, "ENT", 0, 0),
        Node(2, "A-001", 10, 0, spot_id=1, zone="A"),
        Node(3, "B-001", -20, 0, spot_id=2, zone="B"),
    ]
    graph = RoadGraph(nodes, [(1, 2, 10), (1, 3, 20)])
    load = {"A": 1.0, "B": 0.4}
    assert run(ASTAR, graph, 1, {2, 3}, load, weight=0).spot == 1
    busy = run(ASTAR, graph, 1, {2}, load, weight=0.5)
    assert busy.cost == 10 + 0.5 * (10 + PARKING_EFFORT_M)
    assert busy.distance_m == 10
    assert run(ASTAR, graph, 1, {2, 3}, load, weight=0.5).spot == 2


def test_congestion_is_never_negative():
    assert [congestion(load) for load in (0, 0.5, 0.75, 1)] == [0, 0, 0.5, 1]
    with pytest.raises(ValueError):
        driving_cost({}, -1)


# --- the real mock road network ---


@pytest.fixture(scope="module")
def layout():
    data = MockDataset()
    _build_layout(DEFAULT_CONFIG, data)
    return data


def insert_layout(db, layout):
    for model, rows in (
        (Lot, layout.lots),
        (CampusFeature, layout.campus_features),
        (Zone, layout.zones),
        (Spot, layout.spots),
        (GraphNode, layout.graph_nodes),
        (GraphEdge, layout.graph_edges),
    ):
        # RETURNING lets SQLAlchemy send many rows per statement.
        db.execute(insert(model.__table__).returning(model.__table__.c.id), rows).all()
    db.commit()


@pytest.fixture
def graph(db, layout):
    insert_layout(db, layout)
    return load_graph(db)


LOAD = {"W1": 0.97, "W2": 0.94, "C1": 0.8, "NE1": 0.4, "NE2": 0.26}


def problems(graph):
    """Twenty typical mornings at the only gate: (start, goals, load by zone)."""
    (start,) = [n.id for n in graph.nodes.values() if n.code.startswith("ENT")]
    for seed in range(20):
        dice = random.Random(seed)
        goals = {n.id for n in graph.nodes.values() if n.spot_id and dice.random() > LOAD[n.zone]}
        yield start, goals, LOAD


def cheapest_costs(graph, goals, cost_fn):
    """Real cost from every node to its cheapest goal: Dijkstra, backwards from the goals."""
    best = dict.fromkeys(goals, 0.0)
    queue = [(0.0, goal) for goal in goals]
    while queue:
        cost, node = heapq.heappop(queue)
        if cost > best[node]:
            continue
        for edge in graph.edges_from(node):
            other = edge.target.id
            (back,) = (e for e in graph.edges_from(other) if e.target.id == node)
            if cost + cost_fn(back) < best.get(other, float("inf")):
                best[other] = cost + cost_fn(back)
                heapq.heappush(queue, (best[other], other))
    return best


def test_nodes_belong_to_zones(graph, layout):
    zones = {n.code: n.zone for n in graph.nodes.values()}
    assert zones["W1-001"] == zones["W1-01"] == zones["W1-S"] == "W1"
    assert zones["NE2-013"] == "NE2"
    assert zones["R-PS"] is zones["ENT-1"] is None
    walk = {s["id"]: s["walk_m"] for s in layout.spots}
    assert all(n.walk_m == walk[n.spot_id] for n in graph.nodes.values() if n.spot_id)


def test_one_gate_and_every_lot_reachable(graph):
    (gate,) = [n for n in graph.nodes.values() if n.code.startswith("ENT")]
    reached = run(BFS, graph, gate.id, set()).expansion_order  # no goal: explores everything
    assert len(set(reached)) == len(graph.nodes)
    # From the barrier of the West lot one aisle leads north and one south.
    end = next(n.id for n in graph.nodes.values() if n.code == "R-WG")
    assert {e.target.code for e in graph.edges_from(end)} == {"R-BR", "R-C", "W1-S", "W2-S"}


@pytest.mark.parametrize(("weight", "road", "walking"), [(0, 0, 0), (0.5, 0.9, 2), (2, 1, 5)])
def test_heuristic_never_overestimates_and_astar_is_optimal(graph, weight, road, walking):
    for start, goals, load in problems(graph):
        cost_fn = driving_cost(load, weight, road, walking)
        heuristic = straight_line_heuristic(graph, goals, walking)
        real = cheapest_costs(graph, goals, cost_fn)
        assert len(real) == len(graph.nodes)
        for node in graph.nodes.values():
            assert heuristic(node) <= real[node.id] + 1e-9  # admissible
            for edge in graph.edges_from(node.id):  # consistent
                assert heuristic(node) <= cost_fn(edge) + heuristic(edge.target) + 1e-9
        found = run(ASTAR, graph, start, goals, load, weight, road, walking)
        assert found.cost == pytest.approx(real[start])


def test_two_way_traffic_costs_only_on_the_campus_roads(graph):
    edges = [e for n in graph.nodes.values() for e in graph.edges_from(n.id)]
    road = next(e for e in edges if e.source.zone is None and e.target.zone is None)
    aisle = next(e for e in edges if e.source.zone and e.target.zone and not e.target.spot_id)
    busy = driving_cost({}, 1, road_load=1.0)
    assert busy(road) == pytest.approx(2 * road.length_m)  # a full campus: traffic both ways
    assert busy(aisle) == aisle.length_m
    assert driving_cost({}, 1, road_load=0.5)(road) == road.length_m  # half full: no queue


def test_walking_leads_to_spots_near_the_main_building(graph):
    (start,) = [n.id for n in graph.nodes.values() if n.code.startswith("ENT")]
    goals = {n.id for n in graph.nodes.values() if n.spot_id}
    nearest = graph.nodes[run(ASTAR, graph, start, goals).path[-1]]
    walking = graph.nodes[run(ASTAR, graph, start, goals, walking=2).path[-1]]
    # The West and Central lots both start at the junction by the guard booth; the stalls of
    # the Central lot's west row are right at its start, those of the West lot behind a lawn.
    assert nearest.zone in ("W1", "W2", "C1")
    assert walking.walk_m <= nearest.walk_m
    assert walking.walk_m == pytest.approx(min(graph.nodes[g].walk_m for g in goals), abs=8)


def test_another_lot_when_one_is_full(graph):
    """West is full: A* drives on to the Central lot, which is the next one on the road."""
    (start,) = [n.id for n in graph.nodes.values() if n.code.startswith("ENT")]
    load = {**LOAD, "W1": 1.0, "W2": 1.0}
    goals = {n.id for n in graph.nodes.values() if n.spot_id and n.zone[0] != "W"}
    found = run(ASTAR, graph, start, goals, load, 0.5, 0.9, 2)
    assert graph.nodes[found.path[-1]].zone in ("C1", "C2")


def test_no_road_is_shorter_than_the_straight_line(graph):
    for node in graph.nodes.values():
        for edge in graph.edges_from(node.id):
            a, b = edge.source, edge.target
            assert edge.length_m >= hypot(a.x - b.x, a.y - b.y) - 1e-9


def test_astar_is_cheapest_and_beats_bfs_and_dfs_near_the_building(graph):
    """A* always finds the cheapest route and checks fewer nodes than DFS. In the busy West
    lot, where most searches end, it also checks fewer than BFS.

    BFS stops at the spot with the fewest segments, so on this small graph it can be quicker
    to the far lots; but that spot is often not the cheapest one.
    """
    total = dict.fromkeys(Algorithm, 0)
    west = dict.fromkeys((ASTAR, BFS), 0)
    for start, goals, load in problems(graph):
        found = {a: run(a, graph, start, goals, load, 0.5, 0.9, 2) for a in Algorithm}
        for algorithm, result in found.items():
            total[algorithm] += result.nodes_expanded
            assert found[ASTAR].cost <= result.cost + 1e-9
        in_west = {g for g in goals if graph.nodes[g].zone == "W1"}
        for algorithm in west:
            west[algorithm] += run(
                algorithm, graph, start, in_west, load, 0.5, 0.9, 2
            ).nodes_expanded
    assert total[ASTAR] < total[DFS]
    assert west[ASTAR] < west[BFS]


# --- API ---


@pytest.fixture
def lot(db, layout):
    insert_layout(db, layout)
    add_users(db)


def search(api, action="best-spot", user=None, entrance="ENT-1", **body):
    return api.post(
        f"/api/search/{action}",
        json={"entrance": entrance, **body},
        headers=auth(user) if user else {},
    )


def spot_type(layout, spot_id):
    return next(s["type"] for s in layout.spots if s["id"] == spot_id)


def test_best_spot(api, lot, layout):
    settings = get_settings()
    body = search(api).json()
    assert body["algorithm"] == "astar"
    assert body["path"][0] == {"node_id": 1, "x": campus.GATE[0], "y": campus.GATE[1]}
    assert len(body["expansion_order"]) == body["nodes_expanded"]
    spot = next(s for s in layout.spots if s["id"] == body["spot_id"])
    # An empty campus has no congestion: driving plus the weighted walk.
    walk = settings.search_walking_weight * spot["walk_m"]
    assert body["cost"] == pytest.approx(body["distance_m"] + walk)
    meters, on_foot = round(body["distance_m"]), round(spot["walk_m"])
    # The West lot or the Central one: both start by the main building.
    lot_id = next(z["lot_id"] for z in layout.zones if z["id"] == spot["zone_id"])
    chosen = next(row for row in layout.lots if row["id"] == lot_id)
    assert chosen["code"] in ("W", "C")
    start = f"Chose {body['spot_code']} ({chosen['name_en']}): {meters} m from the entrance, "
    start += f"{on_foot} m "
    assert body["explanation"]["en"].startswith(start)
    assert "The lot is 0% full" in body["explanation"]["en"]
    assert chosen["name_ka"] in body["explanation"]["ka"]
    assert spot["type"] in ("regular", "ev")
    other = search(api, algorithm="bfs").json()
    assert other["algorithm"] == "bfs" and other["cost"] >= body["cost"]  # A* is the cheapest


def test_best_spot_in_another_lot_when_the_west_lot_is_full(api, db, lot, layout, clock):
    zone_lot = {z["id"]: z["lot_id"] for z in layout.zones}
    west = [s["id"] for s in layout.spots if zone_lot[s["zone_id"]] == 1]
    db.add_all(
        Event(spot_id=spot, type=EventType.ENTER, timestamp=clock.now() - timedelta(hours=1))
        for spot in west
    )
    db.commit()
    body = search(api).json()
    assert body["spot_code"].startswith("C")
    assert "(Central lot)" in body["explanation"]["en"]


def test_best_spot_respects_role_and_zone(api, lot, layout):
    assert spot_type(layout, search(api, user=102).json()["spot_id"]) == "disabled"
    for algorithm in Algorithm:
        found = search(api, algorithm=algorithm, preferences={"zone": "NE1"}).json()
        assert found["spot_code"].startswith("NE1-")


def test_best_spot_can_be_booked(api, lot, clock):
    first = search(api, user=1).json()
    period = {"start": clock.now().isoformat(), "end": clock.now().replace(hour=11).isoformat()}
    body = {"spot_id": first["spot_id"], **period}
    assert api.post("/api/bookings", json=body, headers=auth(1)).status_code == 201
    assert search(api, user=2).json()["spot_id"] != first["spot_id"]


def test_a_spot_booked_for_later_is_no_match(api, db, lot, clock):
    first = search(api, preferences={"duration_hours": 1}).json()["spot_id"]
    later = {
        "start": clock.now().replace(hour=10, minute=30).isoformat(),
        "end": clock.now().replace(hour=12).isoformat(),
    }
    api.post("/api/bookings", json={"spot_id": first, **later}, headers=auth(1))
    assert db.query(Booking).count() == 1
    assert search(api, preferences={"duration_hours": 1}).json()["spot_id"] == first
    assert search(api, preferences={"duration_hours": 2}).json()["spot_id"] != first


def test_compare(api, lot):
    body = search(api, "compare").json()
    results = {r["algorithm"]: r for r in body["results"]}
    assert list(results) == ["bfs", "dfs", "greedy", "astar"]
    for result in results.values():
        assert result["path"][-1]["node_id"] in body["goals"]
        assert result["time_ms"] > 0
        assert results["astar"]["cost"] <= result["cost"]
        assert len(results["bfs"]["path"]) <= len(result["path"])


def test_search_errors(api, db, lot):
    def error(response):
        return response.status_code, response.json()["detail"]

    assert error(search(api, entrance="W1-S")) == (404, "errors.entrance_not_found")
    assert error(search(api, preferences={"zone": "X"})) == (404, "errors.zone_not_found")
    assert error(search(api, algorithm="magic")) == (422, "errors.validation")
    db.query(Spot).filter(Spot.zone_id == 1).update({"is_active": False})
    db.commit()
    for action in ("best-spot", "compare"):
        response = search(api, action, preferences={"zone": "W1"})
        assert error(response) == (404, "errors.no_matching_spot")


def test_road_graph(api, lot, layout):
    body = api.get("/api/search/graph").json()
    sizes = (len(body["nodes"]), len(body["edges"]))
    assert sizes == (len(layout.graph_nodes), len(layout.graph_edges))
    assert [n["code"] for n in body["nodes"] if n["type"] == "entrance"] == ["ENT-1"]
