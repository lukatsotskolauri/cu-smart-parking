"""Trains every model of ``make train`` and measures it on the last two weeks it has not seen.

1. Regression (linear and gradient boosting) of occupancy and revenue per zone and hour.
2. The LSTM, compared with the regression on exactly the same forecasts: every hour of the test
   weeks, every zone, 1 to 6 hours ahead. "Nothing changes" (the occupancy of the last hour) is
   the baseline that both must beat.
3. K-means clusters of drivers, stored in ``users.driver_cluster``.

AI area: Machine Learning
"""

import time as timer
from collections.abc import Callable
from datetime import datetime, time, timedelta
from pathlib import Path

import numpy as np
from sqlalchemy.orm import Session

from app.ai.ml.regression import MODELS, mae
from app.ai.neural.lstm import HORIZON
from app.core.clock import TBILISI
from app.core.errors import AppError, ErrorKey
from app.services import driver_clusters, ml_store
from app.services.forecast import DAY_HOURS, train_regression
from app.services.ml_data import history_span, load_hourly
from app.services.neural_forecast import describe, forecast_windows, series, train_lstm

TEST_DAYS = 14


def _midnight(day) -> datetime:
    return datetime.combine(day, time(), TBILISI)


def train_all(
    session: Session,
    trained_at: datetime,
    directory: Path | None = None,
    *,
    test_days: int = TEST_DAYS,
    lstm_options: dict | None = None,
    log: Callable[[str], None] = lambda _: None,
) -> dict:
    span = history_span(session)
    if span is None:
        raise AppError(422, ErrorKey.MODELS_NOT_TRAINED)
    start, end = _midnight(span[0]), _midnight(span[1])
    test_from = max(end - timedelta(days=test_days), start + timedelta(days=7))
    timings: dict[str, float] = {}

    clock = timer.perf_counter()
    data = load_hourly(session, start, end)
    train_hours = [h for h in data.hours if h < test_from]
    test_hours = [h for h in data.hours if h >= test_from]
    timings["data"] = timer.perf_counter() - clock
    log(f"{len(data.zones)} zones, {len(train_hours)} hours to learn, {len(test_hours)} to test")

    clock = timer.perf_counter()
    regression, regression_metrics, regression_predictions = train_regression(
        data, train_hours, test_hours
    )
    timings["regression"] = timer.perf_counter() - clock

    clock = timer.perf_counter()
    lstm, training_log, _ = train_lstm(data, test_from, **(lstm_options or {}))
    timings["lstm"] = timer.perf_counter() - clock
    log(f"LSTM: {training_log.epochs} epochs, best {training_log.best_epoch}")

    first_test = data.hours.index(test_from)
    starts = range(first_test, len(data.hours) - HORIZON + 1)
    comparison = compare(lstm, data, starts, regression_predictions)

    clock = timer.perf_counter()
    clusters, points, labels = driver_clusters.train_clusters(session, start, test_from)
    driver_clusters.store(session, points, labels)
    timings["clusters"] = timer.perf_counter() - clock

    metadata = {
        "trained_at": trained_at.isoformat(),
        "trained_until": test_from.isoformat(),
        "test_from": test_from.isoformat(),
        "test_until": end.isoformat(),
        "zones": data.codes,
        "seconds": timings,
        "regression": regression_metrics,
        "lstm": describe(lstm, training_log) | {"comparison": comparison},
        "clusters": driver_clusters.as_json(clusters, points, labels),
    }
    ml_store.save(
        directory or ml_store.models_dir(),
        metadata,
        regression,
        driver_clusters.bundle(clusters, points, labels),
        lstm,
    )
    return metadata


def compare(lstm, data, starts, regression_predictions) -> dict:
    """MAE of the occupancy forecasts on the same windows, overall, in day hours and by the
    number of hours ahead."""
    found, predicted = forecast_windows(lstm, data, starts)
    occupancy = series(data)
    rows: dict[str, list[list[float]]] = {"lstm": [], "persistence": []}
    rows |= {name: [] for name in MODELS}
    actual, day_mask = [], []
    for (zone, t), lstm_row in zip(found.origins, predicted, strict=True):
        hours = data.hours[t : t + HORIZON]
        actual.append(occupancy[zone][t : t + HORIZON])
        day_mask.append([h.hour in DAY_HOURS for h in hours])
        rows["lstm"].append(list(lstm_row))
        rows["persistence"].append([float(occupancy[zone][t - 1])] * HORIZON)
        for name in MODELS:
            rows[name].append([regression_predictions["occupancy", name][zone, h] for h in hours])
    truth, day = np.array(actual), np.array(day_mask)
    result = {"windows": len(found), "horizon": HORIZON, "models": {}}
    for name, values in rows.items():
        values = np.array(values)
        result["models"][name] = {
            "mae": mae(values, truth),
            "mae_day_hours": mae(values[day], truth[day]),
            "mae_by_hours_ahead": [mae(values[:, k], truth[:, k]) for k in range(HORIZON)],
        }
    return result
