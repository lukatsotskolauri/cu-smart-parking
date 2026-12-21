"""Plain Minimax and Alpha-Beta pruning for any two-player game with a depth limit.

AI area: Search
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from math import inf
from typing import Any, Protocol


class Game(Protocol):
    def is_max(self, state: Any) -> bool:
        """Whether the player who wants a high value moves next."""

    def moves(self, state: Any) -> Sequence[tuple[str, Any]]:
        """(name, next state), best guess first; empty if the game is over."""

    def evaluate(self, state: Any) -> float: ...


@dataclass
class GameNode:
    #: The move that led here; empty at the root.
    move: str
    state: Any
    is_max: bool
    #: Alpha-Beta: None if this node was pruned. Below the root, its values may be bounds only.
    value: float | None = None
    children: list["GameNode"] = field(default_factory=list)

    def best_child(self) -> "GameNode | None":
        """The first child with the best value; Alpha-Beta finds the same one at the root."""
        seen = [c for c in self.children if c.value is not None]
        if not seen:
            return None
        return (max if self.is_max else min)(seen, key=lambda c: c.value)

    def best_line(self) -> list["GameNode"]:
        """What happens from here if both sides play their best moves."""
        line = []
        node = self
        while node := node.best_child():
            line.append(node)
        return line

    def evaluated(self) -> Iterator["GameNode"]:
        if self.value is not None:
            yield self
            for child in self.children:
                yield from child.evaluated()


def minimax(game: Game, state: Any, depth: int, move: str = "") -> GameNode:
    """The complete tree down to ``depth`` moves."""
    node = GameNode(move, state, game.is_max(state))
    moves = game.moves(state) if depth > 0 else ()
    if not moves:
        node.value = game.evaluate(state)
        return node
    node.children = [minimax(game, after, depth - 1, name) for name, after in moves]
    node.value = node.best_child().value
    return node


def alpha_beta(
    game: Game, state: Any, depth: int, alpha: float = -inf, beta: float = inf, move: str = ""
) -> GameNode:
    """The same decision, without looking at branches that cannot change it.

    ``alpha`` is what the maximizing player already has for sure, ``beta`` the same for the
    minimizing one. Once alpha >= beta, the opponent will never let the game come here.
    """
    node = GameNode(move, state, game.is_max(state))
    moves = game.moves(state) if depth > 0 else ()
    if not moves:
        node.value = game.evaluate(state)
        return node
    for name, after in moves:
        if alpha >= beta:
            node.children.append(GameNode(name, after, game.is_max(after)))  # pruned
            continue
        child = alpha_beta(game, after, depth - 1, alpha, beta, name)
        node.children.append(child)
        if node.is_max:
            alpha = max(alpha, child.value)
        else:
            beta = min(beta, child.value)
    node.value = node.best_child().value
    return node
