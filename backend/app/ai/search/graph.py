from collections.abc import Iterable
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
    #: Zone code; None on the main road.
    zone: str | None = None


@dataclass(frozen=True)
class Edge:
    """One direction of a road segment."""

    source: Node
    target: Node
    length_m: float


class RoadGraph:
    """Two-way road network."""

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
