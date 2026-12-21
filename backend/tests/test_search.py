"""Search algorithms on small hand-built graphs and on the real mock road network."""

import heapq
import random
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
from app.datasources.mock.config import DEFAULT_CONFIG
from app.datasources.mock.generator import MockDataset, _build_layout
from app.models import Booking, GraphEdge, GraphNode, Spot, Zone
from app.services.spot_search import load_graph
from tests.conftest import add_users, auth

BFS, DFS, GREEDY, ASTAR = Algorithm


def run(algorithm, graph, start, goals, zone_load=None, weight=0.0):
    return SEARCHES[algorithm](
        graph,
        start,
        lambda node: node.id in goals,
        driving_cost(zone_load or {}, weight),
        straight_line_heuristic(graph, goals),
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


def problems(graph):
    """Twenty typical mornings, from both entrances: (start, goals, load by zone)."""
    load = {"A": 0.97, "B": 0.56, "C": 0.56, "D": 0.94, "E": 0.26, "F": 0.95}
    starts = [n.id for n in graph.nodes.values() if n.code.startswith("ENT")]
    assert len(starts) == 2
    for seed in range(20):
        dice = random.Random(seed)
        goals = {n.id for n in graph.nodes.values() if n.spot_id and dice.random() > load[n.zone]}
        for start in starts:
            yield start, goals, load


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


def test_nodes_belong_to_zones(graph):
    zones = {n.code: n.zone for n in graph.nodes.values()}
    assert zones["A-001"] == zones["A-1-01"] == zones["A-1-L"] == "A"
    assert zones["A-GATE-L"] is zones["ENT-1"] is None


@pytest.mark.parametrize("weight", [0, 0.5, 2])
def test_heuristic_never_overestimates_and_astar_is_optimal(graph, weight):
    for start, goals, load in problems(graph):
        cost_fn = driving_cost(load, weight)
        heuristic = straight_line_heuristic(graph, goals)
        real = cheapest_costs(graph, goals, cost_fn)
        assert len(real) == len(graph.nodes) == 800
        for node in graph.nodes.values():
            assert heuristic(node) <= real[node.id] + 1e-9  # admissible
            for edge in graph.edges_from(node.id):  # consistent
                assert heuristic(node) <= cost_fn(edge) + heuristic(edge.target) + 1e-9
        assert run(ASTAR, graph, start, goals, load, weight).cost == pytest.approx(real[start])


def test_no_road_is_shorter_than_the_straight_line(graph):
    for node in graph.nodes.values():
        for edge in graph.edges_from(node.id):
            a, b = edge.source, edge.target
            assert edge.length_m >= hypot(a.x - b.x, a.y - b.y) - 1e-9


def test_astar_expands_fewer_nodes_than_bfs(graph):
    """Overall, for any free spot; and in every single case when one zone is wanted.

    With many free spots BFS can stumble over one early, so it may win a single search.
    """
    total = dict.fromkeys(Algorithm, 0)
    for start, goals, load in problems(graph):
        for algorithm in Algorithm:
            total[algorithm] += run(algorithm, graph, start, goals, load, 0.5).nodes_expanded
        in_e = {g for g in goals if graph.nodes[g].zone == "E"}
        astar, bfs = (run(a, graph, start, in_e, load, 0.5) for a in (ASTAR, BFS))
        assert astar.nodes_expanded < bfs.nodes_expanded
    assert total[ASTAR] < 0.8 * total[BFS]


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
    body = search(api).json()
    assert body["algorithm"] == "astar"
    assert body["path"][0] == {"node_id": 1, "x": -20, "y": 60}
    assert len(body["expansion_order"]) == body["nodes_expanded"]
    assert body["cost"] == body["distance_m"]  # an empty lot has no congestion
    start = f"Chose {body['spot_code']}: {round(body['distance_m'])} m from the entrance, zone "
    assert body["explanation"]["en"].startswith(start)
    assert "0% full" in body["explanation"]["en"] and "0%-ით" in body["explanation"]["ka"]
    assert spot_type(layout, body["spot_id"]) in ("regular", "ev")
    other = search(api, entrance="ENT-2", algorithm="bfs").json()
    assert other["algorithm"] == "bfs" and other["spot_id"] != body["spot_id"]


def test_best_spot_respects_role_and_zone(api, lot, layout):
    assert spot_type(layout, search(api, user=102).json()["spot_id"]) == "disabled"
    for algorithm in Algorithm:
        found = search(api, algorithm=algorithm, preferences={"zone": "E"}).json()
        assert found["spot_code"].startswith("E-")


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

    assert error(search(api, entrance="A-1-L")) == (404, "errors.entrance_not_found")
    assert error(search(api, preferences={"zone": "X"})) == (404, "errors.zone_not_found")
    assert error(search(api, algorithm="magic")) == (422, "errors.validation")
    db.query(Spot).filter(Spot.zone_id == 1).update({"is_active": False})
    db.commit()
    for action in ("best-spot", "compare"):
        response = search(api, action, preferences={"zone": "A"})
        assert error(response) == (404, "errors.no_matching_spot")


def test_road_graph(api, lot):
    body = api.get("/api/search/graph").json()
    assert (len(body["nodes"]), len(body["edges"])) == (800, 817)
    assert [n["code"] for n in body["nodes"] if n["type"] == "entrance"] == ["ENT-1", "ENT-2"]
