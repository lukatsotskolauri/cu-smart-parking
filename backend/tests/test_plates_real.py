"""Real phone photos of plates in tests/plates_real, named after their plate."""

import re
from pathlib import Path

import pytest

from app.ai.vision.recognizers import easyocr_installed
from app.core.config import get_settings
from app.services.plate_recognition import load_cnn, recognize

FOLDER = Path(__file__).parent / "plates_real"
PHOTOS = sorted(p for p in FOLDER.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
PLATE_IN_NAME = re.compile(r"[A-Z]{2}-\d{3}-[A-Z]{2}")


@pytest.mark.skipif(not PHOTOS, reason="no photos in tests/plates_real")
@pytest.mark.parametrize("photo", PHOTOS, ids=[p.name for p in PHOTOS])
def test_real_photo(photo):
    settings = get_settings()
    if not (easyocr_installed() and settings.plate_easyocr) and not load_cnn(
        settings.ml_models_dir
    ):
        pytest.skip("no real reader: install the ocr extra or run make train")
    expected = PLATE_IN_NAME.search(photo.stem.upper())
    assert expected, f"name the photo after its plate, like AA-123-BB.jpg: {photo.name}"
    reading = recognize(photo.read_bytes(), settings).reading
    assert reading.method != "mock"
    assert reading.plate == expected[0], (
        f"{reading.method} read {reading.raw_text!r} (confidence {reading.confidence})"
    )
