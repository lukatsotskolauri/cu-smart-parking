"""Trains the character CNN on synthetic plates and tests it on the 200 plates of
``app/datasources/mock/plates``, which it never saw.

AI area: Neural Networks
"""

import os
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
from random import Random

from app.ai.vision.cnn import read_plate, train, weight_count
from app.ai.vision.dataset import from_file, rendered
from app.ai.vision.synthetic import random_plate
from app.services.plate_recognition import save_cnn

PLATES_DIR = Path(__file__).resolve().parents[1] / "datasources" / "mock" / "plates"
#: Each worker loads NumPy and SciPy; more than a few only fight for memory.
MAX_WORKERS = 4


def test_files(directory: Path = PLATES_DIR) -> list[Path]:
    """The saved synthetic plates."""
    return sorted(directory.glob("*.jpg"))


def _parallel(function, jobs: list, workers: int | None) -> list:
    workers = min(workers or os.cpu_count() or 1, MAX_WORKERS, max(len(jobs), 1))
    if workers == 1:
        return [function(job) for job in jobs]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(function, jobs, chunksize=16))


def samples(cut_plates: Iterable[tuple[str, list | None]]) -> tuple[list, list[str], int, int]:
    """Characters with their labels, from the plates the segmentation could cut."""
    chars, labels, cut, total = [], [], 0, 0
    for plate, found in cut_plates:
        total += 1
        if found:
            cut += 1
            chars.extend(found)
            labels.extend(plate.replace("-", ""))
    return chars, labels, cut, total


def train_plate_cnn(
    directory: Path,
    trained_at: datetime,
    *,
    train_plates: int = 600,
    epochs: int = 12,
    workers: int | None = None,
    test: list[Path] | None = None,
    seed: int = 1,
    log: Callable[[str], None] = lambda _: None,
) -> dict:
    started = time.perf_counter()
    rng = Random(seed)
    log(f"Rendering {train_plates} training plates...")
    jobs = [(random_plate(rng), rng.randrange(2**31)) for _ in range(train_plates)]
    chars, labels, cut, total = samples(_parallel(rendered, jobs, workers))
    log(f"  {cut} of {total} cut into 7 characters: {len(chars)} characters")
    model, training = train(chars, labels, epochs=epochs)

    test = test_files() if test is None else test
    right_chars = all_chars = right_plates = test_cut = 0
    for plate, found in _parallel(from_file, test, workers):
        if not found:
            continue
        test_cut += 1
        read, _ = read_plate(model, found)
        all_chars += 7
        right_chars += sum(a == b for a, b in zip(read, plate, strict=True) if a != "-")
        right_plates += read == plate
    metadata = {
        "trained_at": trained_at.isoformat(),
        "train_plates": total,
        "train_characters": len(chars),
        "epochs": training.epochs,
        "weights": weight_count(model),
        "train_accuracy": round(training.train_accuracy, 4),
        "test_plates": len(test),
        "test_segmented": round(test_cut / max(len(test), 1), 4),
        "test_char_accuracy": round(right_chars / max(all_chars, 1), 4),
        "test_plate_accuracy": round(right_plates / max(len(test), 1), 4),
        "seconds": round(time.perf_counter() - started, 1),
    }
    save_cnn(directory, model, metadata)
    return metadata
