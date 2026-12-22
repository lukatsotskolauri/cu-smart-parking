"""Regression of hourly zone occupancy and revenue: linear regression, then gradient boosting.

Linear regression adds up one number per zone, weekday, hour and lecture count, so it cannot
learn that 9:00 on a Monday is different from 9:00 on a Saturday. Gradient boosting builds many
small decision trees, each correcting the errors of the ones before, and can learn such
combinations.

AI area: Machine Learning
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import LinearRegression

#: What is predicted, and the bounds of a sensible answer (revenue has no upper bound).
TARGETS = {"occupancy": (0.0, 1.0), "revenue": (0.0, None)}
MODELS = ("linear", "boosting")


def make_model(name: str):
    if name == "linear":
        return LinearRegression()
    if name == "boosting":
        return HistGradientBoostingRegressor(
            max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=0
        )
    raise ValueError(f"unknown model: {name}")


@dataclass
class Regressor:
    """A fitted model of one target, which keeps its answers within the bounds."""

    target: str
    name: str
    model: object

    def predict(self, x: Sequence[Sequence[float]]) -> np.ndarray:
        low, high = TARGETS[self.target]
        return np.clip(self.model.predict(np.asarray(x, dtype=float)), low, high)


def fit(target: str, name: str, x, y) -> Regressor:
    model = make_model(name)
    model.fit(np.asarray(x, dtype=float), np.asarray(y, dtype=float))
    return Regressor(target, name, model)


def mae(predicted, actual) -> float:
    """Mean absolute error."""
    return float(np.mean(np.abs(np.asarray(predicted) - np.asarray(actual))))
