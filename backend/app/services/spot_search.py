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
from app.models import GraphEdge, GraphNode, GraphNodeType, Lot, Spot, SpotType, Zone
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
    #: The same for the whole campus: the traffic on the campus roads, in and out.
    road_load: float = 0.0
    #: Zone code -> (lot code, lot name in ka, en), for the explanation.
    lots: dict[str, tuple[str, str, str]] | None = None
    #: Share of taken spots by lot code.
    lot_load: dict[str, float] | None = None


@dataclass(frozen=True)
class Recommendation:
    algorithm: Algorithm
    result: SearchResult
    #: Fastest of several runs.
    time_ms: float
    explanation: Explanation


def load_graph(session: Session) -> RoadGraph:
    spots = session.execute(
        select(Spot.id, Zone.code, Spot.walk_m).join(Zone, Zone.id == Spot.zone_id)
    )
    zone_of_spot, walk = {}, {}
    for spot_id, code, walk_m in spots:
        zone_of_spot[spot_id], walk[spot_id] = code, walk_m
    zones = set(zone_of_spot.values())

    def zone(node: GraphNode) -> str | None:
        if node.spot_id is not None:
            return zone_of_spot[node.spot_id]
        # Aisle nodes are called "<zone>-…"; the campus roads ("R-…") belong to no zone.
        prefix = node.code.partition("-")[0]
        return prefix if prefix in zones else None

    nodes = [
        Node(n.id, n.code, n.x, n.y, n.spot_id, zone(n), walk.get(n.spot_id, 0.0))
        for n in session.scalars(select(GraphNode))
    ]
    segments = session.execute(
        select(GraphEdge.from_node_id, GraphEdge.to_node_id, GraphEdge.length_m)
    )
    return RoadGraph(nodes, ((a, b, length) for a, b, length in segments))


def zone_loads(snapshot: OccupancySnapshot) -> dict[str, float]:
    total = Counter(s.zone_code for s in snapshot.spots)
    free = Counter(s.zone_code for s in snapshot.spots if s.status == SpotStatus.FREE)
    return {code: 1 - free[code] / count for code, count in total.items()}


def campus_load(snapshot: OccupancySnapshot) -> float:
    if not snapshot.spots:
        return 0.0
    return 1 - sum(s.status == SpotStatus.FREE for s in snapshot.spots) / len(snapshot.spots)


def lot_loads(
    zone_load: dict[str, float], sizes: dict[str, int], lots: dict[str, tuple[str, str, str]]
) -> dict[str, float]:
    taken: Counter[str] = Counter()
    total: Counter[str] = Counter()
    for zone, load in zone_load.items():
        lot = lots[zone][0]
        taken[lot] += load * sizes[zone]
        total[lot] += sizes[zone]
    return {lot: taken[lot] / total[lot] for lot in total if total[lot]}


def build_problem(
    session: Session,
    source: DataSource,
    types: Collection[SpotType],
    entrance: str,
    zone: str | None,
    start: datetime,
    duration: timedelta,
    *,
    zone_load: dict[str, float] | None = None,
    observed_at: datetime | None = None,
) -> SearchProblem:
    """Goals are the spots that can really be booked for the whole stay.

    The congestion is the occupancy at ``observed_at`` (default: the start), or ``zone_load``
    if given: a forecast for a start in the future, which the driver cannot observe yet.
    """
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
    snapshot = source.get_current_occupancy(observed_at or start)
    observed = zone_loads(snapshot)
    zone_load = {code: (zone_load or {}).get(code, load) for code, load in observed.items()}
    rows = session.execute(
        select(Zone.code, Zone.capacity, Lot.code, Lot.name_ka, Lot.name_en).join(
            Lot, Lot.id == Zone.lot_id
        )
    ).all()
    lots = {zone: (lot, ka, en) for zone, _, lot, ka, en in rows}
    sizes = Counter(s.zone_code for s in snapshot.spots)
    total = sum(sizes.values()) or 1
    return SearchProblem(
        graph,
        entrance_id,
        goals,
        zone_load,
        road_load=sum(zone_load[code] * size for code, size in sizes.items()) / total,
        lots=lots,
        lot_load=lot_loads(zone_load, dict(sizes), lots),
    )


def recommend(
    problem: SearchProblem,
    algorithms: Collection[Algorithm],
    congestion_weight: float,
    walking_weight: float = 0.0,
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
                driving_cost(
                    problem.zone_load, congestion_weight, problem.road_load, walking_weight
                ),
                straight_line_heuristic(problem.graph, problem.goals, walking_weight),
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
    walk = round(spot.walk_m)
    load = round(problem.zone_load[spot.zone] * 100)
    how = result.explanation
    if problem.lots and spot.zone in problem.lots:
        lot, ka, en = problem.lots[spot.zone]
        lot_load = round((problem.lot_load or {}).get(lot, 0) * 100)
        return Explanation(
            ka=f"არჩეულია {spot.code} ({ka}): შესასვლელიდან {meters} მ, მთავარ კორპუსამდე "
            f"{walk} მ ფეხით. პარკინგი {lot_load}%-ით, სექცია {spot.zone} {load}%-ით არის "
            f"დატვირთული. {how.ka}",
            en=f"Chose {spot.code} ({en}): {meters} m from the entrance, {walk} m on foot to "
            f"the main building. The lot is {lot_load}% full, section {spot.zone} {load}%. "
            f"{how.en}",
        )
    return Explanation(
        ka=f"არჩეულია {spot.code}: შესასვლელიდან {meters} მ, ზონა {spot.zone} "
        f"{load}%-ით არის დატვირთული. {how.ka}",
        en=f"Chose {spot.code}: {meters} m from the entrance, zone {spot.zone} "
        f"is {load}% full. {how.en}",
    )


# --- one spot for one period, for the lecture suggestions and the assistant ---


@dataclass(frozen=True)
class SpotChoice:
    spot_id: int
    spot_code: str
    zone_code: str
    spot_type: SpotType
    #: Driving from the entrance, and walking to the main building.
    distance_m: float
    walk_m: float
    explanation: Explanation


def main_entrance(session: Session) -> str:
    code = session.scalar(
        select(GraphNode.code)
        .where(GraphNode.type == GraphNodeType.ENTRANCE)
        .order_by(GraphNode.id)
        .limit(1)
    )
    if code is None:
        raise AppError(404, ErrorKey.ENTRANCE_NOT_FOUND)
    return code


def best_spot(
    session: Session,
    source: DataSource,
    types: Collection[SpotType],
    start: datetime,
    end: datetime,
    *,
    congestion_weight: float,
    walking_weight: float,
    zone: str | None = None,
    zone_load: dict[str, float] | None = None,
    observed_at: datetime | None = None,
) -> SpotChoice:
    """The spot that A* finds from the main entrance for [start, end).
    ``errors.no_matching_spot`` (404) if none is free."""
    problem = build_problem(
        session,
        source,
        types,
        main_entrance(session),
        zone,
        start,
        end - start,
        zone_load=zone_load,
        observed_at=observed_at,
    )
    (found,) = recommend(problem, [Algorithm.ASTAR], congestion_weight, walking_weight)
    node = problem.graph.nodes[found.result.path[-1]]
    spot_type = session.scalar(select(Spot.type).where(Spot.id == node.spot_id))
    assert spot_type is not None and node.spot_id is not None and node.zone is not None
    return SpotChoice(
        spot_id=node.spot_id,
        spot_code=node.code,
        zone_code=node.zone,
        spot_type=spot_type,
        distance_m=found.result.distance_m,
        walk_m=node.walk_m,
        explanation=found.explanation,
    )
