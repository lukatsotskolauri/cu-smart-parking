"""The trained models on disk (``ML_MODELS_DIR``, by default ``backend/models``), written by
``make train``.

    metadata.json   when and on what they were trained, and every metric
    regression.joblib   linear regression and gradient boosting, for occupancy and revenue
    clusters.joblib     the scaler, K-means and the drivers' points
    lstm.pt             the weights of the LSTM (its shape is in the metadata)

Without them the endpoints answer ``errors.models_not_trained`` instead of failing.

AI area: Machine Learning
"""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import torch

from app.ai.neural.lstm import LstmConfig, OccupancyLSTM
from app.core.config import get_settings
from app.core.errors import AppError, ErrorKey

METADATA, REGRESSION, CLUSTERS, LSTM = (
    "metadata.json",
    "regression.joblib",
    "clusters.joblib",
    "lstm.pt",
)
FILES = (METADATA, REGRESSION, CLUSTERS, LSTM)


def models_dir() -> Path:
    return Path(get_settings().ml_models_dir)


def save(
    directory: Path,
    metadata: dict[str, Any],
    regression: dict,
    clusters: dict,
    lstm: OccupancyLSTM,
) -> None:
    """Writes every file next to the old ones first, so that a running server never reads half
    of a new set."""
    directory.mkdir(parents=True, exist_ok=True)
    parts = {
        REGRESSION: lambda path: joblib.dump(regression, path),
        CLUSTERS: lambda path: joblib.dump(clusters, path),
        LSTM: lambda path: torch.save(lstm.state_dict(), path),
        METADATA: lambda path: path.write_text(json.dumps(metadata, indent=2), encoding="utf-8"),
    }
    for name, write in parts.items():
        temporary = directory / f"{name}.new"
        write(temporary)
        temporary.replace(directory / name)


@dataclass
class TrainedModels:
    metadata: dict[str, Any]
    regression: dict
    clusters: dict
    lstm: OccupancyLSTM


def load() -> TrainedModels:
    """The models of ``make train``; ``errors.models_not_trained`` when a file is missing."""
    directory = models_dir()
    paths = [directory / name for name in FILES]
    if not all(path.is_file() for path in paths):
        raise AppError(503, ErrorKey.MODELS_NOT_TRAINED)
    return _load(str(directory), max(path.stat().st_mtime_ns for path in paths))


@lru_cache(maxsize=2)
def _load(directory: str, _changed: int) -> TrainedModels:
    """Cached until ``make train`` writes new files."""
    folder = Path(directory)
    try:
        metadata = json.loads((folder / METADATA).read_text(encoding="utf-8"))
        lstm = OccupancyLSTM(LstmConfig.from_json(metadata["lstm"]["config"]))
        lstm.load_state_dict(torch.load(folder / LSTM, weights_only=True))
        lstm.eval()
        return TrainedModels(
            metadata=metadata,
            regression=joblib.load(folder / REGRESSION),
            clusters=joblib.load(folder / CLUSTERS),
            lstm=lstm,
        )
    except (OSError, KeyError, ValueError, RuntimeError, EOFError) as error:
        # Files of an older version, or broken ones: train again.
        raise AppError(503, ErrorKey.MODELS_NOT_TRAINED) from error
