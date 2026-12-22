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


def driving_cost(
    zone_load: Mapping[str, float],
    congestion_weight: float,
    road_load: float = 0.0,
    walking_weight: float = 0.0,
) -> CostFn:
    """Length in meters, plus a penalty for driving through or parking in busy sections, plus
    the walk from the spot to the main building.

    ``road_load``: the share of taken spots on the whole campus. The gate is the only way in
    and out, so every parked car drives the campus roads twice: a full campus means traffic in
    both directions, which costs like a full section.

    With weight 1, a meter inside a completely full zone costs as much as two on a free road.
    Nothing here is negative, so the straight-line heuristic stays admissible.
    """
    if congestion_weight < 0 or walking_weight < 0:
        raise ValueError("weights must not be negative")
    road_penalty = congestion_weight * congestion(road_load)

    def cost(edge: Edge) -> float:
        walk = walking_weight * edge.target.walk_m if edge.target.spot_id is not None else 0.0
        zone = edge.target.zone or edge.source.zone
        if zone is None:
            return edge.length_m * (1 + road_penalty) + walk
        meters = edge.length_m
        if edge.target.spot_id is not None:
            meters += PARKING_EFFORT_M
        penalty = congestion_weight * congestion(zone_load.get(zone, 0.0)) * meters
        return edge.length_m + penalty + walk

    return cost


def straight_line_heuristic(
    graph: RoadGraph, goals: Collection[int], walking_weight: float = 0.0
) -> Heuristic:
    """Distance as the crow flies to a goal, plus the weighted walk from that goal; the
    smallest such sum over all goals. 0 on a goal.

    No road is shorter than the straight line, no penalty is negative, and the walk of a spot
    is paid on the edge into it, so this never overestimates the real cost (admissible). It
    also never drops by more than the cost of an edge (consistent), so A* does not have to
    expand a node twice.
    """
    goal_set = set(goals)
    points = [
        (graph.nodes[g].x, graph.nodes[g].y, walking_weight * graph.nodes[g].walk_m)
        for g in goal_set
    ]
    known: dict[int, float] = {}

    def estimate(node: Node) -> float:
        if node.id in goal_set:
            return 0.0
        if node.id not in known:
            known[node.id] = min(
                (hypot(node.x - x, node.y - y) + walk for x, y, walk in points), default=0.0
            )
        return known[node.id]

    return estimate
