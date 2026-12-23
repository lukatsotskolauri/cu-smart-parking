"""Readers of a plate in a prepared photo: EasyOCR (a pretrained CRNN, optional), our own
character CNN, and a simulated reader for when no real one is installed.

AI area: Neural Networks
"""

import importlib.util
from dataclasses import dataclass
from functools import lru_cache
from statistics import mean

import numpy as np
from PIL import Image
from scipy import ndimage

from app.ai.vision.cnn import CharCNN, read_plate
from app.ai.vision.plates import PLATE, normalize_plate
from app.ai.vision.preprocess import Box, Prepared, crop, deskew, segment

_ALLOWED = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-"


@dataclass(frozen=True)
class Reading:
    plate: str | None
    confidence: float
    #: easyocr, cnn or mock (simulated).
    method: str
    raw_text: str
    #: Where the plate is, in pixels of the prepared photo; None = the whole photo.
    box: Box | None


def easyocr_installed() -> bool:
    return importlib.util.find_spec("easyocr") is not None


@lru_cache(maxsize=1)
def _reader():
    import easyocr

    # The first call loads the models (and downloads them once, about 100 MB).
    return easyocr.Reader(["en"], gpu=False, verbose=False)


def _regions(prepared: Prepared, boxes: list[Box]) -> list[tuple[Box | None, np.ndarray]]:
    return [(box, deskew(crop(prepared.gray, box))) for box in boxes] + [(None, prepared.gray)]


def read_easyocr(prepared: Prepared, boxes: list[Box]) -> Reading | None:
    reader = _reader()
    for box, region in _regions(prepared, boxes):
        zoom = max(1.0, 64 / region.shape[0])  # the recognizer wants letters of some size
        if zoom > 1:
            region = ndimage.zoom(region, zoom, order=1)
        pixels = (np.clip(region, 0, 1) * 255).astype(np.uint8)
        results = reader.readtext(pixels, allowlist=_ALLOWED, detail=1, paragraph=False)
        if not results:
            continue
        results.sort(key=lambda r: min(point[0] for point in r[0]))
        text = " ".join(r[1] for r in results)
        found = normalize_plate(text)
        if found:
            plate, fixes = found
            confidence = mean(float(r[2]) for r in results) * 0.9**fixes
            where = _text_box([r[0] for r in results], zoom, box, prepared.gray.shape)
            return Reading(plate, round(confidence, 3), "easyocr", text, where)
    return None


def _text_box(polygons, zoom: float, region: Box | None, shape: tuple[int, ...]) -> Box:
    """Where the text is in the photo: EasyOCR's corners, out of the zoomed region. The small
    turn of deskew() is left out; it moves the corners by a few pixels."""
    points = np.array([point for polygon in polygons for point in polygon], dtype=float) / zoom
    if region is not None:
        points += (region.x, region.y)
    x0, y0 = np.clip(points.min(axis=0), 0, None)
    x1, y1 = np.minimum(points.max(axis=0), (shape[1], shape[0]))
    return Box(int(x0), int(y0), max(1, int(x1 - x0)), max(1, int(y1 - y0)))


def read_cnn(model: CharCNN, prepared: Prepared, boxes: list[Box]) -> Reading | None:
    for box in boxes:
        chars = segment(deskew(crop(prepared.gray, box)))
        if chars:
            plate, confidence = read_plate(model, chars)
            return Reading(plate, round(confidence, 3), "cnn", plate.replace("-", ""), box)
    return None


def read_mock(image: Image.Image, fallback: str | None) -> Reading:
    """Simulated: the plate written into a synthetic image, or the one we expect."""
    plate = image.info.get("plate") or image.info.get("comment")
    if isinstance(plate, bytes):
        plate = plate.decode(errors="ignore")
    if not (isinstance(plate, str) and PLATE.match(plate)):
        plate = fallback
    return Reading(plate, 1.0 if plate else 0.0, "mock", plate or "", None)
