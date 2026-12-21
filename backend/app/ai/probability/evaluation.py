"""How good are predicted probabilities?

AI area: Uncertainty
"""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Bin:
    """Predictions of similar size: ideally, ``predicted`` equals ``observed``."""

    low: float
    high: float
    count: int
    predicted: float
    observed: float


@dataclass(frozen=True)
class Report:
    count: int
    base_rate: float
    #: Share of correct answers if 50% or more means "yes", and if always giving the usual answer.
    accuracy: float
    baseline_accuracy: float
    #: Mean squared error (0 = perfect), and the same for always predicting the base rate.
    brier: float
    baseline_brier: float
    #: Average gap between predicted and observed over all bins, weighted by their size.
    calibration_error: float
    bins: list[Bin]


def evaluate(predictions: Sequence[tuple[float, bool, int]], bins: int = 10) -> Report:
    """From (predicted probability, what happened, how often)."""
    count = sum(n for _, _, n in predictions)
    if not count:
        raise ValueError("nothing to evaluate")
    base = sum(n for _, happened, n in predictions if happened) / count
    grouped: list[list[float]] = [[0, 0.0, 0.0] for _ in range(bins)]
    for p, happened, n in predictions:
        group = grouped[min(int(p * bins), bins - 1)]
        group[0] += n
        group[1] += p * n
        group[2] += happened * n
    filled = [
        Bin(i / bins, (i + 1) / bins, int(n), p / n, yes / n)
        for i, (n, p, yes) in enumerate(grouped)
        if n
    ]
    return Report(
        count=count,
        base_rate=base,
        accuracy=sum(n for p, happened, n in predictions if (p >= 0.5) == happened) / count,
        baseline_accuracy=max(base, 1 - base),
        brier=sum(n * (p - happened) ** 2 for p, happened, n in predictions) / count,
        baseline_brier=base * (1 - base),
        calibration_error=sum(b.count * abs(b.predicted - b.observed) for b in filled) / count,
        bins=filled,
    )
