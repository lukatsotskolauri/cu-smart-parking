"""LSTM forecasts of every zone for the next hours, from the previous 48 hours.

AI area: Neural Networks
"""

from collections.abc import Sequence
from datetime import datetime

import numpy as np

from app.ai.neural.lstm import (
    HORIZON,
    LstmConfig,
    OccupancyLSTM,
    TrainingLog,
    calendar_matrix,
    predict,
    train,
    weight_count,
    windows,
)
from app.services.ml_data import HourlyData


def series(data: HourlyData) -> dict[str, np.ndarray]:
    """The occupancy of every zone, hour by hour."""
    return {
        zone: np.array([data.occupancy[zone, hour] for hour in data.hours], dtype=np.float32)
        for zone in data.codes
    }


def lecture_scale(data: HourlyData, hours: Sequence[datetime]) -> float:
    counts = [
        max(data.calendars[h].lectures_starting, data.calendars[h].lectures_ending) for h in hours
    ]
    return float(max(counts, default=1) or 1)


def train_lstm(
    data: HourlyData, train_until: datetime, **options
) -> tuple[OccupancyLSTM, TrainingLog, LstmConfig]:
    """Learns from forecasts whose hours ahead all lie before ``train_until``."""
    learned = [h for h in data.hours if h < train_until]
    config = LstmConfig(zones=tuple(data.codes), lecture_scale=lecture_scale(data, learned))
    calendar = calendar_matrix([data.calendars[h] for h in data.hours], config.lecture_scale)
    starts = range(config.lookback, len(learned) - HORIZON + 1)
    model, log = train(config, windows(config, series(data), calendar, starts), **options)
    return model, log, config


def forecast_windows(model: OccupancyLSTM, data: HourlyData, starts: Sequence[int]):
    """For every zone and every start (an index of ``data.hours``): the windows and the
    predictions of the hours from that start on."""
    config = model.config
    calendar = calendar_matrix([data.calendars[h] for h in data.hours], config.lecture_scale)
    found = windows(config, series(data), calendar, starts)
    return found, predict(model, found)


def describe(model: OccupancyLSTM, log: TrainingLog) -> dict:
    return {
        "config": model.config.to_json(),
        "weights": weight_count(model),
        "epochs": log.epochs,
        "best_epoch": log.best_epoch,
        "train_loss": log.train_loss,
        "validation_loss": log.validation_loss,
    }
