"""BFS, DFS, Greedy best-first and A* behind one interface.

All four are the same loop: take a node from the frontier, stop if it is a goal, otherwise add
its neighbours. Only the order in which the frontier returns nodes differs. Every algorithm
tests for the goal when it takes a node out, so the numbers of expanded nodes are comparable.

AI area: Search
"""

import heapq
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from app.ai.search.costs import CostFn, Heuristic
from app.ai.search.graph import Edge, Node, RoadGraph
from app.core.explanation import Explanation

GoalTest = Callable[[Node], bool]


class Algorithm(StrEnum):
    BFS = "bfs"
    DFS = "dfs"
    GREEDY = "greedy"
    ASTAR = "astar"


@dataclass(frozen=True)
class SearchResult:
    #: Node ids from the start to the goal; empty if no goal can be reached.
    path: list[int]
    #: Id of the parking spot at the end of the path.
    spot: int | None
    #: Sum of ``cost_fn`` along the path, also for algorithms that ignore it while searching.
    cost: float
    #: Length of the path in meters, without any penalty.
    distance_m: float
    nodes_expanded: int
    #: Node ids in the order they were taken from the frontier; the last one is the goal.
    expansion_order: list[int]
    explanation: Explanation


class Search(Protocol):
    def __call__(
        self,
        graph: RoadGraph,
        start: int,
        goal_test: GoalTest,
        cost_fn: CostFn,
        heuristic: Heuristic,
    ) -> SearchResult: ...


#: How each algorithm chooses, for the explanation: (ka, en).
_REASONS = {
    Algorithm.BFS: (
        "BFS პოულობს გზას ყველაზე ნაკლები მონაკვეთით, მანძილს კი არ ითვალისწინებს",
        "BFS finds the route with the fewest segments but ignores distance",
    ),
    Algorithm.DFS: (
        "DFS ერთ გზას ბოლომდე მიჰყვება და პირველივე ნაპოვნ ადგილს ირჩევს",
        "DFS follows one road to its end and takes the first spot it meets",
    ),
    Algorithm.GREEDY: (
        "Greedy ყოველთვის იქით მიდის, სადაც ადგილი პირდაპირი ხაზით ყველაზე ახლოსაა",
        "Greedy always moves to where a spot is closest in a straight line",
    ),
    Algorithm.ASTAR: (
        "A* ითვალისწინებს მანძილსაც და დატვირთვასაც და უმცირესი ღირებულების გზას იძლევა",
        "A* weighs distance and congestion and guarantees the lowest cost",
    ),
}


def _finish(
    algorithm: Algorithm,
    node: Node | None,
    came_by: dict[int, Edge],
    order: list[int],
    cost: CostFn,
) -> SearchResult:
    if node is None:
        return SearchResult(
            path=[],
            spot=None,
            cost=0.0,
            distance_m=0.0,
            nodes_expanded=len(order),
            expansion_order=order,
            explanation=Explanation(
                ka="შესაბამის ადგილამდე გზა ვერ მოიძებნა.",
                en="No route to a matching spot was found.",
            ),
        )
    edges: list[Edge] = []
    here = node
    while here.id in came_by:
        edges.append(came_by[here.id])
        here = edges[-1].source
    edges.reverse()
    ka, en = _REASONS[algorithm]
    return SearchResult(
        path=[here.id, *(e.target.id for e in edges)],
        spot=node.spot_id,
        cost=sum(cost(e) for e in edges),
        distance_m=sum(e.length_m for e in edges),
        nodes_expanded=len(order),
        expansion_order=order,
        explanation=Explanation(
            ka=f"{ka} (შემოწმდა {len(order)} კვანძი).", en=f"{en} ({len(order)} nodes checked)."
        ),
    )


def bfs(
    graph: RoadGraph, start: int, goal_test: GoalTest, cost_fn: CostFn, heuristic: Heuristic
) -> SearchResult:
    """Breadth-first: a queue. Fewest edges; ignores cost and heuristic."""
    frontier = deque([start])
    seen = {start}
    came_by: dict[int, Edge] = {}
    order: list[int] = []
    while frontier:
        current = frontier.popleft()
        order.append(current)
        if goal_test(graph.nodes[current]):
            return _finish(Algorithm.BFS, graph.nodes[current], came_by, order, cost_fn)
        for edge in graph.edges_from(current):
            if edge.target.id not in seen:
                seen.add(edge.target.id)
                came_by[edge.target.id] = edge
                frontier.append(edge.target.id)
    return _finish(Algorithm.BFS, None, came_by, order, cost_fn)


def dfs(
    graph: RoadGraph, start: int, goal_test: GoalTest, cost_fn: CostFn, heuristic: Heuristic
) -> SearchResult:
    """Depth-first: a stack. No guarantee about the route; ignores cost and heuristic."""
    frontier: list[tuple[int, Edge | None]] = [(start, None)]
    visited: set[int] = set()
    came_by: dict[int, Edge] = {}
    order: list[int] = []
    while frontier:
        current, edge = frontier.pop()
        if current in visited:
            continue
        visited.add(current)
        if edge is not None:
            came_by[current] = edge
        order.append(current)
        if goal_test(graph.nodes[current]):
            return _finish(Algorithm.DFS, graph.nodes[current], came_by, order, cost_fn)
        # Reversed, so that the first neighbour ends up on top of the stack.
        for edge in reversed(graph.edges_from(current)):
            if edge.target.id not in visited:
                frontier.append((edge.target.id, edge))
    return _finish(Algorithm.DFS, None, came_by, order, cost_fn)


def _best_first(
    algorithm: Algorithm,
    graph: RoadGraph,
    start: int,
    goal_test: GoalTest,
    cost_fn: CostFn,
    priority: Callable[[float, Node], float],
) -> SearchResult:
    """A priority queue; ``priority(cost so far, node)`` decides who is next."""
    best = {start: 0.0}
    # On equal priority the node farther along the way comes first, then the lower id.
    frontier = [(priority(0.0, graph.nodes[start]), 0.0, start)]
    came_by: dict[int, Edge] = {}
    done: set[int] = set()
    order: list[int] = []
    while frontier:
        _, _, current = heapq.heappop(frontier)
        if current in done:
            continue  # an older, more expensive entry
        done.add(current)
        order.append(current)
        if goal_test(graph.nodes[current]):
            return _finish(algorithm, graph.nodes[current], came_by, order, cost_fn)
        for edge in graph.edges_from(current):
            target = edge.target
            cost = best[current] + cost_fn(edge)
            if target.id not in done and cost < best.get(target.id, float("inf")):
                best[target.id] = cost
                came_by[target.id] = edge
                heapq.heappush(frontier, (priority(cost, target), -cost, target.id))
    return _finish(algorithm, None, came_by, order, cost_fn)


def greedy(
    graph: RoadGraph, start: int, goal_test: GoalTest, cost_fn: CostFn, heuristic: Heuristic
) -> SearchResult:
    """Greedy best-first: f = h. Fast, but blind to the cost paid so far."""
    return _best_first(
        Algorithm.GREEDY, graph, start, goal_test, cost_fn, lambda _, node: heuristic(node)
    )


def astar(
    graph: RoadGraph, start: int, goal_test: GoalTest, cost_fn: CostFn, heuristic: Heuristic
) -> SearchResult:
    """A*: f = g + h. Cheapest route if the heuristic is consistent (see ``costs``)."""
    return _best_first(
        Algorithm.ASTAR,
        graph,
        start,
        goal_test,
        cost_fn,
        lambda cost, node: cost + heuristic(node),
    )


SEARCHES: dict[Algorithm, Search] = {
    Algorithm.BFS: bfs,
    Algorithm.DFS: dfs,
    Algorithm.GREEDY: greedy,
    Algorithm.ASTAR: astar,
}
