"""A discrete Hidden Markov Model: supervised estimation, forward algorithm, Viterbi.

AI area: Uncertainty
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import log


def _normalize(weights: Sequence[float]) -> list[float]:
    total = sum(weights)
    return [w / total for w in weights]


@dataclass(frozen=True)
class HiddenMarkovModel:
    states: tuple[str, ...]
    symbols: tuple[str, ...]
    #: P(first state)
    initial: tuple[float, ...]
    #: transition[i][j] = P(next state j | state i)
    transition: tuple[tuple[float, ...], ...]
    #: emission[i][k] = P(symbol k | state i)
    emission: tuple[tuple[float, ...], ...]

    @classmethod
    def estimate(
        cls,
        states: Sequence[str],
        symbols: Sequence[str],
        sequences: Iterable[Sequence[tuple[str, str]]],
        alpha: float = 1.0,
    ) -> "HiddenMarkovModel":
        """Count in sequences of (true state, symbol), with Laplace smoothing."""
        first: Counter[str] = Counter()
        moves: Counter[tuple[str, str]] = Counter()
        seen: Counter[tuple[str, str]] = Counter()
        for sequence in sequences:
            if sequence:
                first[sequence[0][0]] += 1
            seen.update(sequence)
            moves.update((a[0], b[0]) for a, b in zip(sequence, sequence[1:], strict=False))
        return cls(
            states=tuple(states),
            symbols=tuple(symbols),
            initial=tuple(_normalize([first[s] + alpha for s in states])),
            transition=tuple(
                tuple(_normalize([moves[a, b] + alpha for b in states])) for a in states
            ),
            emission=tuple(
                tuple(_normalize([seen[s, k] + alpha for k in symbols])) for s in states
            ),
        )

    def forward(self, observations: Sequence[str]) -> list[list[float]]:
        """P(state now | everything observed so far) after every observation.

        Normalizing in every step gives the belief directly and avoids tiny numbers.
        """
        beliefs: list[list[float]] = []
        for symbol in observations:
            prior = self.predict(beliefs[-1]) if beliefs else self.initial
            k = self.symbols.index(symbol)
            beliefs.append(
                _normalize([p * e[k] for p, e in zip(prior, self.emission, strict=True)])
            )
        return beliefs

    def predict(self, belief: Sequence[float], steps: int = 1) -> list[float]:
        """The belief after some steps without observations."""
        result = list(belief)
        for _ in range(steps):
            result = [
                sum(p * row[j] for p, row in zip(result, self.transition, strict=True))
                for j in range(len(self.states))
            ]
        return result

    def viterbi(self, observations: Sequence[str]) -> list[str]:
        """The single most likely sequence of states for the whole observation sequence."""
        if not observations:
            return []
        size = range(len(self.states))
        k = self.symbols.index(observations[0])
        score = [log(self.initial[j]) + log(self.emission[j][k]) for j in size]
        came_from: list[list[int]] = []
        for symbol in observations[1:]:
            k = self.symbols.index(symbol)
            best = [
                max(size, key=lambda i, j=j: score[i] + log(self.transition[i][j])) for j in size
            ]
            score = [
                score[best[j]] + log(self.transition[best[j]][j]) + log(self.emission[j][k])
                for j in size
            ]
            came_from.append(best)
        path = [max(size, key=lambda j: score[j])]
        for best in reversed(came_from):
            path.append(best[path[-1]])
        return [self.states[j] for j in reversed(path)]
