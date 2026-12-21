"""Finds the best free spot from an entrance with the algorithms in ``app.ai.search``.

AI area: Search
"""

import time
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.search import (
    SEARCHES,
    Algorithm,
    Node,
    RoadGraph,
    SearchResult,
    driving_cost,
    straight_line_heuristic,
)
from app.core.errors import AppError, ErrorKey
from app.core.explanation import Explanation
from app.datasources import DataSource, OccupancySnapshot, SpotStatus
from app.models import GraphEdge, GraphNode, GraphNodeType, Spot, SpotType, Zone
from app.services.alternatives import open_spots

#: The searches take about a millisecond, so one measurement would be mostly noise.
TIMING_RUNS = 5


@dataclass(frozen=True)
class SearchProblem:
    graph: RoadGraph
    start: int
    #: Node ids of the spots that fit the driver.
    goals: frozenset[int]
    #: Share of taken (occupied or booked) spots by zone code.
    zone_load: dict[str, float]


@dataclass(frozen=True)
class Recommendation:
    algorithm: Algorithm
    result: SearchResult
    #: Fastest of several runs.
    time_ms: float
    explanation: Explanation


def load_graph(session: Session) -> RoadGraph:
    spots = session.execute(select(Spot.id, Zone.code).join(Zone, Zone.id == Spot.zone_id))
    zone_of_spot = {spot_id: code for spot_id, code in spots}
    zones = set(zone_of_spot.values())

    def zone(node: GraphNode) -> str | None:
        if node.spot_id is not None:
            return zone_of_spot[node.spot_id]
        # Aisles are called "<zone>-<aisle>-…". Gates ("<zone>-GATE-…") are on the main road,
        # where drivers to other zones pass as well.
        prefix, _, rest = node.code.partition("-")
        return prefix if prefix in zones and not rest.startswith("GATE") else None

    nodes = [
        Node(n.id, n.code, n.x, n.y, n.spot_id, zone(n)) for n in session.scalars(select(GraphNode))
    ]
    segments = session.execute(
        select(GraphEdge.from_node_id, GraphEdge.to_node_id, GraphEdge.length_m)
    )
    return RoadGraph(nodes, ((a, b, length) for a, b, length in segments))


def zone_loads(snapshot: OccupancySnapshot) -> dict[str, float]:
    total = Counter(s.zone_code for s in snapshot.spots)
    free = Counter(s.zone_code for s in snapshot.spots if s.status == SpotStatus.FREE)
    return {code: 1 - free[code] / count for code, count in total.items()}


def build_problem(
    session: Session,
    source: DataSource,
    types: Collection[SpotType],
    entrance: str,
    zone: str | None,
    start: datetime,
    duration: timedelta,
) -> SearchProblem:
    """Goals are the spots that can really be booked for the whole stay."""
    entrance_id = session.scalar(
        select(GraphNode.id).where(
            GraphNode.code == entrance, GraphNode.type == GraphNodeType.ENTRANCE
        )
    )
    if entrance_id is None:
        raise AppError(404, ErrorKey.ENTRANCE_NOT_FOUND)
    if zone is not None and session.scalar(select(Zone.id).where(Zone.code == zone)) is None:
        raise AppError(404, ErrorKey.ZONE_NOT_FOUND)

    graph = load_graph(session)
    spots = {s.id for s in open_spots(session, source, types, start, start + duration)}
    goals = frozenset(
        n.id for n in graph.nodes.values() if n.spot_id in spots and zone in (None, n.zone)
    )
    if not goals:
        raise AppError(404, ErrorKey.NO_MATCHING_SPOT)
    return SearchProblem(graph, entrance_id, goals, zone_loads(source.get_current_occupancy(start)))


def recommend(
    problem: SearchProblem, algorithms: Collection[Algorithm], congestion_weight: float
) -> list[Recommendation]:
    found = []
    for algorithm in algorithms:
        times = []
        for _ in range(TIMING_RUNS):
            started = time.perf_counter()
            # The heuristic remembers its values, so every run needs a new one.
            result = SEARCHES[algorithm](
                problem.graph,
                problem.start,
                lambda node: node.id in problem.goals,
                driving_cost(problem.zone_load, congestion_weight),
                straight_line_heuristic(problem.graph, problem.goals),
            )
            times.append(time.perf_counter() - started)
        if not result.path:
            raise AppError(404, ErrorKey.NO_MATCHING_SPOT)
        found.append(
            Recommendation(algorithm, result, min(times) * 1000, _explain(problem, result))
        )
    return found


def _explain(problem: SearchProblem, result: SearchResult) -> Explanation:
    """Which spot and why, followed by how the algorithm works."""
    spot = problem.graph.nodes[result.path[-1]]
    meters = round(result.distance_m)
    load = round(problem.zone_load[spot.zone] * 100)
    how = result.explanation
    return Explanation(
        ka=f"არჩეულია {spot.code}: შესასვლელიდან {meters} მ, ზონა {spot.zone} "
        f"{load}%-ით არის დატვირთული. {how.ka}",
        en=f"Chose {spot.code}: {meters} m from the entrance, zone {spot.zone} "
        f"is {load}% full. {how.en}",
    )
