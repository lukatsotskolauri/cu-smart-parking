"""Naive Bayes for a yes/no question, with Laplace smoothing.

AI area: Uncertainty
"""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from math import exp, log

Features = Mapping[str, object]


@dataclass(frozen=True)
class Evidence:
    """What one condition contributes: how often it was seen with each answer."""

    feature: str
    value: object
    yes_count: int
    yes_total: int
    p_if_yes: float
    no_count: int
    no_total: int
    p_if_no: float


class NaiveBayes:
    """P(yes | x) is proportional to P(yes) * P(x1 | yes) * P(x2 | yes) * ...

    Laplace smoothing adds ``alpha`` imaginary observations to every value, so a combination
    that never occurred gets a small probability instead of 0.
    """

    def __init__(self, values: Mapping[str, Sequence[object]], alpha: float = 1.0) -> None:
        self.values = {feature: tuple(options) for feature, options in values.items()}
        self.alpha = alpha
        self.totals: Counter[bool] = Counter()
        self.counts: Counter[tuple[str, object, bool]] = Counter()

    def add(self, x: Features, answer: bool, times: int = 1) -> None:
        self.totals[answer] += times
        for feature in self.values:
            self.counts[feature, x[feature], answer] += times

    def prior(self) -> float:
        a = self.alpha
        return (self.totals[True] + a) / (self.totals.total() + 2 * a)

    def likelihood(self, feature: str, value: object, answer: bool) -> float:
        """P(feature = value | answer); adds up to 1 over all values of the feature."""
        options = self.values[feature]
        if value not in options:
            raise ValueError(f"unknown value for {feature}: {value!r}")
        seen = self.counts[feature, value, answer]
        return (seen + self.alpha) / (self.totals[answer] + self.alpha * len(options))

    def probability(self, x: Features) -> float:
        prior = self.prior()
        log_odds = log(prior / (1 - prior))
        for feature in self.values:
            log_odds += log(
                self.likelihood(feature, x[feature], True)
                / self.likelihood(feature, x[feature], False)
            )
        return 1 / (1 + exp(-log_odds))

    def evidence(self, x: Features) -> list[Evidence]:
        return [
            Evidence(
                feature=feature,
                value=x[feature],
                yes_count=self.counts[feature, x[feature], True],
                yes_total=self.totals[True],
                p_if_yes=self.likelihood(feature, x[feature], True),
                no_count=self.counts[feature, x[feature], False],
                no_total=self.totals[False],
                p_if_no=self.likelihood(feature, x[feature], False),
            )
            for feature in self.values
        ]
