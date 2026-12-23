"""Search algorithms: BFS, DFS, Greedy best-first and A* (route to the best spot).

Pure Python without a database: ``app.services.spot_search`` builds the graph and picks the goals.

AI area: Search
"""

from app.ai.search.algorithms import SEARCHES, Algorithm, SearchResult
from app.ai.search.costs import driving_cost, straight_line_heuristic
from app.ai.search.graph import Edge, Node, RoadGraph, distances_from

__all__ = [
    "SEARCHES",
    "Algorithm",
    "Edge",
    "Node",
    "RoadGraph",
    "SearchResult",
    "distances_from",
    "driving_cost",
    "straight_line_heuristic",
]
