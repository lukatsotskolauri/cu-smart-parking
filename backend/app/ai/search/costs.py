"""Edge costs and the heuristic for routes to a parking spot.

AI area: Search
"""

from collections.abc import Callable, Collection, Mapping
from math import hypot

from app.ai.search.graph import Edge, Node, RoadGraph

CostFn = Callable[[Edge], float]
Heuristic = Callable[[Node], float]

#: A zone that is at most this full costs nothing extra.
BUSY_FROM = 0.5
#: Ending in a zone counts like this many meters of driving in it: finding the way between
#: other cars, waiting for them and maneuvering.
PARKING_EFFORT_M = 40.0


def congestion(load: float) -> float:
    """0 up to a half-full zone, then rising evenly to 1 for a full one."""
    return max(0.0, load - BUSY_FROM) / (1 - BUSY_FROM)


def driving_cost(zone_load: Mapping[str, float], congestion_weight: float) -> CostFn:
    """Length in meters plus a penalty for driving through, or parking in, busy zones.

    With weight 1, a meter inside a completely full zone costs as much as two on a free road.
    The penalty is never negative, so the straight-line heuristic stays admissible.
    """
    if congestion_weight < 0:
        raise ValueError("congestion_weight must not be negative")

    def cost(edge: Edge) -> float:
        zone = edge.target.zone or edge.source.zone
        if zone is None:
            return edge.length_m
        meters = edge.length_m
        if edge.target.spot_id is not None:
            meters += PARKING_EFFORT_M
        return edge.length_m + congestion_weight * congestion(zone_load.get(zone, 0.0)) * meters

    return cost


def straight_line_heuristic(graph: RoadGraph, goals: Collection[int]) -> Heuristic:
    """Distance as the crow flies to the closest goal node.

    No road is shorter than the straight line and no penalty is negative, so this never
    overestimates the real cost (admissible). It also never drops by more than the cost of an
    edge (consistent), so A* does not have to expand a node twice.
    """
    points = [(graph.nodes[g].x, graph.nodes[g].y) for g in goals]
    known: dict[int, float] = {}

    def estimate(node: Node) -> float:
        if node.id not in known:
            known[node.id] = min((hypot(node.x - x, node.y - y) for x, y in points), default=0.0)
        return known[node.id]

    return estimate
