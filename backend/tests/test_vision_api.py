"""POST /api/vision/recognize-plate: a photo of the car checks in its booking."""

import importlib.util

import pytest

from app.core.config import get_settings
from tests.conftest import auth
from tests.test_bookings_api import assert_error, book

pytestmark = pytest.mark.usefixtures("parking")


@pytest.fixture
def mock_only(app, tmp_path):
    """No EasyOCR and no trained CNN: the simulated reader."""
    settings = get_settings().model_copy(update={"plate_easyocr": False, "ml_models_dir": tmp_path})
    app.dependency_overrides[get_settings] = lambda: settings
    return settings


def sample(api, user=1) -> bytes:
    response = api.get("/api/vision/sample-plate", headers=auth(user))
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    return response.content


def upload(api, data: bytes, user=1, check_in=True):
    return api.post(
        "/api/vision/recognize-plate",
        files={"image": ("car.jpg", data, "image/jpeg")},
        data={"check_in": str(check_in).lower()},
        headers=auth(user),
    )


def test_a_synthetic_photo_checks_in_the_booking(api, mock_only):
    booking = book(api, start=0.0, end=2.0).json()  # 09:00, now
    body = upload(api, sample(api)).json()
    assert (body["plate"], body["method"], body["simulated"]) == ("AA-001-BB", "mock", True)
    assert body["status"] == "checked_in"
    assert body["booking"]["id"] == booking["id"]
    assert body["booking"]["status"] == "checked_in"
    assert body["booking"]["check_in_method"] == "plate"
    assert "Simulated" in body["explanation"]["en"] and "სიმულაცია" in body["explanation"]["ka"]


def test_without_a_booking(api, mock_only):
    assert upload(api, sample(api)).json()["status"] == "no_booking"


def test_somebody_elses_car_looks_unknown(api, mock_only):
    book(api, start=0.0, end=2.0)
    photo = sample(api, user=1)
    assert upload(api, photo, user=2).json()["status"] == "no_booking"
    # An admin at the gate checks in any car.
    body = upload(api, photo, user=103).json()
    assert body["status"] == "checked_in" and body["booking"]["spot_code"] == "A-001"


def test_only_reading(api, mock_only):
    book(api, start=0.0, end=2.0)
    assert upload(api, sample(api), check_in=False).json()["status"] == "not_asked"


def test_a_failed_check_in_keeps_the_reading(api, mock_only):
    book(api, start=3.0, end=4.0)  # 12:00: far too early
    body = upload(api, sample(api)).json()
    assert body["plate"] == "AA-001-BB"
    assert (body["status"], body["error_key"]) == ("check_in_failed", "errors.check_in_too_early")


def test_bad_uploads(api, mock_only, app):
    assert_error(upload(api, b"not an image"), 422, "errors.invalid_image")
    small = mock_only.model_copy(update={"plate_max_megabytes": 1})
    app.dependency_overrides[get_settings] = lambda: small
    assert_error(upload(api, b"x" * (1024 * 1024 + 10)), 413, "errors.image_too_large")
    response = api.post("/api/vision/recognize-plate", files={"image": ("a.jpg", b"x")})
    assert_error(response, 401, "errors.not_authenticated")


def test_status(api, mock_only):
    assert api.get("/api/vision/status").json() == {"easyocr": False, "cnn": None, "method": "mock"}


@pytest.mark.skipif(importlib.util.find_spec("easyocr") is None, reason="EasyOCR not installed")
def test_easyocr_reads_the_synthetic_plate(api, app, tmp_path):
    settings = get_settings().model_copy(update={"plate_easyocr": True, "ml_models_dir": tmp_path})
    app.dependency_overrides[get_settings] = lambda: settings
    book(api, start=0.0, end=2.0)
    body = upload(api, sample(api)).json()
    assert (body["method"], body["simulated"], body["plate"]) == ("easyocr", False, "AA-001-BB")
    assert body["status"] == "checked_in" and body["region"] is not None
