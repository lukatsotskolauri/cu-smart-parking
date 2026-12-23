"""Reads the plate in an uploaded photo and checks in the booking of its car.

The order: EasyOCR when it is installed, then our own character CNN once ``make train`` has
trained it. Without EasyOCR, a plate no real reader could read is simulated (``mock``), so
that the demo still runs.

AI area: Neural Networks
"""

import json
import os
import pickle
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import torch
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.vision.cnn import CharCNN
from app.ai.vision.preprocess import find_plates, load_image, prepare
from app.ai.vision.recognizers import (
    Reading,
    easyocr_installed,
    read_cnn,
    read_easyocr,
    read_mock,
)
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.models import Booking, BookingStatus, CheckInMethod, User, UserRole
from app.services.bookings import BookingService

CNN_WEIGHTS = "plate_cnn.pt"
CNN_METADATA = "plate_cnn.json"


# --- the trained CNN ---


def save_cnn(directory: Path, model: CharCNN, metadata: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name, write in (
        (CNN_WEIGHTS, lambda path: torch.save(model.state_dict(), path)),
        (CNN_METADATA, lambda path: path.write_text(json.dumps(metadata, indent=2), "utf-8")),
    ):
        temporary = directory / f"{name}.new"
        write(temporary)
        os.replace(temporary, directory / name)


def load_cnn(directory: Path) -> tuple[CharCNN, dict] | None:
    weights = directory / CNN_WEIGHTS
    try:
        return _load_cnn(str(directory), weights.stat().st_mtime)
    except (OSError, KeyError, ValueError, RuntimeError, EOFError, pickle.UnpicklingError):
        return None


@lru_cache(maxsize=2)
def _load_cnn(directory: str, _mtime: float) -> tuple[CharCNN, dict]:
    model = CharCNN()
    model.load_state_dict(torch.load(Path(directory) / CNN_WEIGHTS, weights_only=True))
    model.eval()
    metadata = json.loads((Path(directory) / CNN_METADATA).read_text("utf-8"))
    return model, metadata


# --- recognition ---


@dataclass(frozen=True)
class Recognition:
    reading: Reading
    #: Size of the uploaded photo after turning it upright, and the plate in it.
    width: int
    height: int
    box: tuple[float, float, float, float] | None

    @property
    def simulated(self) -> bool:
        return self.reading.method == "mock"


def recognize(data: bytes, settings: Settings, expected: str | None = None) -> Recognition:
    """``expected``: the plate the simulated reader returns for a photo it cannot know."""
    if len(data) > settings.plate_max_megabytes * 1024 * 1024:
        raise AppError(413, ErrorKey.IMAGE_TOO_LARGE, megabytes=settings.plate_max_megabytes)
    try:
        image = load_image(data)
    except ValueError as error:
        raise AppError(422, ErrorKey.INVALID_IMAGE) from error
    prepared = prepare(image)
    boxes = find_plates(prepared.gray)

    reading: Reading | None = None
    use_easyocr = settings.plate_easyocr and easyocr_installed()
    if use_easyocr:
        reading = read_easyocr(prepared, boxes)
    if reading is None and (cnn := load_cnn(settings.ml_models_dir)):
        found = read_cnn(cnn[0], prepared, boxes)
        if found and found.confidence >= 0.5:
            reading = found
    if reading is None:
        reading = (
            read_mock(image, expected)
            if not use_easyocr
            else Reading(None, 0.0, "easyocr", "", None)
        )

    box = None
    if reading.box is not None:
        b = reading.box.scaled(prepared.scale)
        box = (
            b.x / image.width,
            b.y / image.height,
            b.width / image.width,
            b.height / image.height,
        )
    return Recognition(reading, image.width, image.height, box)


# --- check-in ---


@dataclass(frozen=True)
class PlateCheckIn:
    #: checked_in, no_booking (also: the plate of somebody else) or unreadable.
    status: str
    booking: Booking | None = None


def owner_of(session: Session, plate: str) -> User | None:
    return session.scalar(select(User).where(User.plate_number == plate))


def check_in_by_plate(
    service: BookingService, caller: User, plate: str | None, now: datetime
) -> PlateCheckIn:
    """Drivers check in their own car; admins, at the gate, any car. Somebody else's plate
    looks like an unknown one, so that the photo tells nothing about other drivers."""
    if plate is None:
        return PlateCheckIn("unreadable")
    owner = owner_of(service.session, plate)
    if owner is None or (owner.id != caller.id and caller.role != UserRole.ADMIN):
        return PlateCheckIn("no_booking")
    # The booking that waits for a check-in and starts soonest; the service says whether it
    # is too early.
    booking = service.session.scalar(
        select(Booking)
        .where(
            Booking.user_id == owner.id,
            Booking.status == BookingStatus.BOOKED,
            Booking.check_in_deadline > now,
        )
        .order_by(func.lower(Booking.period))
        .limit(1)
    )
    if booking is None:
        return PlateCheckIn("no_booking")
    return PlateCheckIn("checked_in", service.check_in(owner, booking.id, CheckInMethod.PLATE))
