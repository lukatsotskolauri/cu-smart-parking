"""Regression forecasts of every zone, hour by hour: occupancy and tariff revenue.

AI area: Machine Learning
"""

from collections.abc import Sequence
from datetime import datetime

from app.ai.ml.features import encode
from app.ai.ml.regression import MODELS, TARGETS, Regressor, fit, mae
from app.services.ml_data import HourlyData

#: Hours with traffic; at night the zones are empty and every model is right.
DAY_HOURS = range(8, 20)


def rows(data: HourlyData, hours: Sequence[datetime]):
    """(zone, hour), features, and the value of every target."""
    keys, x, y = [], [], {target: [] for target in TARGETS}
    for hour in hours:
        for zone in data.codes:
            keys.append((zone, hour))
            x.append(encode(data.calendars[hour], zone, data.codes))
            y["occupancy"].append(data.occupancy[zone, hour])
            y["revenue"].append(data.revenue.get((zone, hour), 0.0))
    return keys, x, y


def train_regression(
    data: HourlyData, train_hours: Sequence[datetime], test_hours: Sequence[datetime]
) -> tuple[dict[str, dict[str, Regressor]], dict, dict]:
    """Models by target and name, their MAE on the test hours (all hours and day hours), and
    their predictions of the test hours by (target, name) -> {(zone, hour): value}."""
    _, x_train, y_train = rows(data, train_hours)
    keys, x_test, y_test = rows(data, test_hours)
    day = [i for i, (_, hour) in enumerate(keys) if hour.hour in DAY_HOURS]
    models: dict[str, dict[str, Regressor]] = {}
    metrics: dict = {}
    predictions: dict = {}
    for target in TARGETS:
        models[target], metrics[target] = {}, {}
        for name in MODELS:
            model = fit(target, name, x_train, y_train[target])
            predicted = model.predict(x_test)
            models[target][name] = model
            metrics[target][name] = {
                "mae": mae(predicted, y_test[target]),
                "mae_day_hours": mae(predicted[day], [y_test[target][i] for i in day]),
            }
            predictions[target, name] = dict(zip(keys, predicted.tolist(), strict=True))
        # What the models have to beat: always the average of the training hours.
        average = sum(y_train[target]) / len(y_train[target])
        metrics[target]["average"] = {
            "mae": mae([average] * len(keys), y_test[target]),
            "mae_day_hours": mae([average] * len(day), [y_test[target][i] for i in day]),
        }
    return models, metrics, predictions


def predict_hours(
    model: Regressor, data: HourlyData, hours: Sequence[datetime]
) -> dict[tuple[str, datetime], float]:
    keys, x, _ = rows(data, hours)
    return dict(zip(keys, model.predict(x).tolist(), strict=True)) if keys else {}
