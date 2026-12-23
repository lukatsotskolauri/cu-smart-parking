"""The road network of the campus: one gate, the campus roads, the aisles of the lots, spots.

AI area: Search
"""

import heapq
from collections.abc import Collection, Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Node:
    id: int
    code: str
    #: Position in meters.
    x: float
    y: float
    #: Only for nodes that are parking spots.
    spot_id: int | None = None
    #: Zone (section) code; None on the campus roads.
    zone: str | None = None
    #: Spots only: walking distance to the main building.
    walk_m: float = 0.0


@dataclass(frozen=True)
class Edge:
    """One direction of a road segment."""

    source: Node
    target: Node
    length_m: float


class RoadGraph:
    """Two-way road network: the gate is the entrance and the exit, so every road carries
    traffic in both directions."""

    def __init__(self, nodes: Iterable[Node], segments: Iterable[tuple[int, int, float]]) -> None:
        self.nodes = {node.id: node for node in nodes}
        self._edges: dict[int, list[Edge]] = {node_id: [] for node_id in self.nodes}
        for a, b, length in segments:
            self._edges[a].append(Edge(self.nodes[a], self.nodes[b], length))
            self._edges[b].append(Edge(self.nodes[b], self.nodes[a], length))
        for edges in self._edges.values():
            edges.sort(key=lambda e: e.target.id)  # results must not depend on the row order

    def edges_from(self, node_id: int) -> list[Edge]:
        return self._edges[node_id]


def distances_from(graph: RoadGraph, starts: Collection[int]) -> dict[int, float]:
    """Driving distance in meters from the nearest start to every node (Dijkstra)."""
    best = dict.fromkeys(starts, 0.0)
    queue = [(0.0, node_id) for node_id in starts]
    while queue:
        distance, node_id = heapq.heappop(queue)
        if distance > best[node_id]:
            continue
        for edge in graph.edges_from(node_id):
            candidate = distance + edge.length_m
            if candidate < best.get(edge.target.id, float("inf")):
                best[edge.target.id] = candidate
                heapq.heappush(queue, (candidate, edge.target.id))
    return best
