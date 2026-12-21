"""Backtracking with MRV and forward checking, for problems in which neighbouring variables
must take different values (as in list colouring).

Requests are variables, spots are values, and two requests are neighbours if they overlap in
time. The solver itself knows nothing about parking.

AI area: Optimization
"""

from collections import Counter
from collections.abc import Callable, Collection, Hashable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any, TypeVar

X = TypeVar("X", bound=Hashable)
V = TypeVar("V", bound=Hashable)


@dataclass
class Stats:
    """Adds up over all calls that share it."""

    #: Values tried, i.e. nodes of the search tree.
    nodes: int = 0
    backtracks: int = 0
    #: How often a search was given up at the node limit, so its "no" is not proven.
    gave_up: int = 0


class _NodeLimitReached(Exception):
    pass


@dataclass
class _Search:
    domains: dict[Any, set[Any]]
    neighbours: Mapping[Any, Collection[Any]]
    order_values: Callable[[Any, set[Any], Mapping[Any, Any]], Iterable[Any]]
    rank: Callable[[Any], tuple]
    stats: Stats
    max_nodes: int
    assignment: dict[Any, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.bit = {x: 1 << i for i, x in enumerate(self.domains)}
        self.open = sum(self.bit.values())  # variables without a value
        #: For every value, the variables that may still take it, as a bit mask.
        self.wanted_by: Counter[Any] = Counter()
        for x, values in self.domains.items():
            for value in values:
                self.wanted_by[value] |= self.bit[x]
        self.dead_ends: set[Hashable] = set()
        self.nodes_left = self.max_nodes

    def _situation(self) -> Hashable:
        """Two situations with the same key have the same prospects: values that the same
        variables want are interchangeable, so only their number matters. Without this, proving
        that ten cars do not fit into nine equal spots would take 9! steps."""
        groups = Counter(mask & self.open for mask in self.wanted_by.values())
        del groups[0]
        return self.open, frozenset(groups.items())

    def run(self) -> bool:
        if not self.open:
            return True
        if self.dead_ends and self._situation() in self.dead_ends:
            return False
        # MRV: the variable with the fewest remaining values, unless a rank goes first.
        x = min(
            (x for x in self.domains if x not in self.assignment),
            key=lambda x: (self.rank(x), len(self.domains[x])),
        )
        failed: set[int] = set()
        for value in list(self.order_values(x, self.domains[x], self.assignment)):
            group = self.wanted_by[value] & self.open
            if group in failed:
                continue
            if self.nodes_left == 0:
                raise _NodeLimitReached
            self.nodes_left -= 1
            self.stats.nodes += 1

            self.assignment[x] = value
            self.open ^= self.bit[x]
            # Forward checking: neighbours lose this value, and none may be left without any.
            pruned = [
                y
                for y in self.neighbours[x]
                if y not in self.assignment and value in self.domains[y]
            ]
            for y in pruned:
                self.domains[y].remove(value)
                self.wanted_by[value] ^= self.bit[y]
            if all(self.domains[y] for y in pruned) and self.run():
                return True

            for y in pruned:
                self.domains[y].add(value)
                self.wanted_by[value] ^= self.bit[y]
            self.open ^= self.bit[x]
            del self.assignment[x]
            self.stats.backtracks += 1
            failed.add(group)
        self.dead_ends.add(self._situation())
        return False


def solve(
    domains: Mapping[X, Collection[V]],
    neighbours: Mapping[X, Collection[X]],
    order_values: Callable[[X, set[V], Mapping[X, V]], Iterable[V]],
    rank: Callable[[X], tuple] = lambda x: (),
    stats: Stats | None = None,
    max_nodes: int = 5_000,
) -> dict[X, V] | None:
    """A value for every variable so that neighbours differ, or None if there is none.

    ``order_values(variable, domain, assignment)`` returns the domain, best value first.
    Variables with a smaller ``rank`` choose first; MRV decides between equal ranks. Because
    the last choice is the first to be revised, an earlier variable gives up its favourite
    value only if there is no solution otherwise.
    """
    stats = stats if stats is not None else Stats()
    if not all(domains.values()):
        return None
    copies = {x: set(values) for x, values in domains.items()}
    search = _Search(copies, neighbours, order_values, rank, stats, max_nodes)
    try:
        return search.assignment if search.run() else None
    except _NodeLimitReached:
        stats.gave_up += 1
        return None


def can_all_differ(domains: Mapping[X, Collection[V]]) -> bool:
    """Whether every variable can get a value of its own (bipartite matching, Kuhn).

    A quick proof that a group of mutual neighbours has no solution, which spares the search
    from trying all combinations.
    """
    owner: dict[V, X] = {}

    def place(x: X, tried: set[V]) -> bool:
        for value in domains[x]:
            if value not in tried:
                tried.add(value)
                if value not in owner or place(owner[value], tried):
                    owner[value] = x
                    return True
        return False

    return all(place(x, set()) for x in domains)
