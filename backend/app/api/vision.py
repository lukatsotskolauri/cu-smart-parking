"""Reads licence plates in photos and checks in the booking of the car.

AI area: Neural Networks
"""

import io
from random import Random
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.ai.vision.recognizers import easyocr_installed
from app.ai.vision.synthetic import render_scene
from app.api.bookings import BookingOut, ServiceDep, _to_out
from app.core.config import Settings, get_settings
from app.core.errors import AppError, error_responses
from app.core.explanation import Explanation
from app.core.security import CurrentUser
from app.services.plate_recognition import check_in_by_plate, load_cnn, recognize

router = APIRouter(prefix="/vision", tags=["vision"])
SettingsDep = Annotated[Settings, Depends(get_settings)]

Method = Literal["easyocr", "cnn", "mock"]


class CnnMetrics(BaseModel):
    weights: int
    test_plates: int
    test_segmented: float
    test_char_accuracy: float
    test_plate_accuracy: float
    trained_at: str


class VisionStatus(BaseModel):
    easyocr: bool = Field(description="EasyOCR is installed and switched on")
    cnn: CnnMetrics | None = Field(description="The trained character CNN; None before make train")
    #: What reads a plate first.
    method: Method


class Region(BaseModel):
    """The plate in the photo, as shares of its width and height."""

    x: float
    y: float
    width: float
    height: float


class RecognizeOut(BaseModel):
    plate: str | None
    confidence: float
    method: Method
    simulated: bool = Field(description="mock: no real reader could read the plate")
    raw_text: str
    region: Region | None
    status: Literal["checked_in", "no_booking", "unreadable", "check_in_failed", "not_asked"]
    booking: BookingOut | None
    error_key: str | None = Field(description="Why the check-in failed: an error key")
    error_params: dict
    explanation: Explanation


def _status(settings: Settings) -> VisionStatus:
    use_easyocr = settings.plate_easyocr and easyocr_installed()
    cnn = load_cnn(settings.ml_models_dir)
    metrics = CnnMetrics.model_validate(cnn[1]) if cnn else None
    method: Method = "easyocr" if use_easyocr else ("cnn" if cnn else "mock")
    return VisionStatus(easyocr=use_easyocr, cnn=metrics, method=method)


@router.get("/status", response_model=VisionStatus)
def vision_status(settings: SettingsDep) -> VisionStatus:
    return _status(settings)


@router.post(
    "/recognize-plate", response_model=RecognizeOut, responses=error_responses(401, 413, 422)
)
async def recognize_plate(
    user: CurrentUser,
    service: ServiceDep,
    settings: SettingsDep,
    image: Annotated[UploadFile, File(description="A photo of the car's plate")],
    check_in: Annotated[bool, Form(description="Check in the car's booking")] = True,
) -> RecognizeOut:
    """Finds the plate, reads it and, for the caller's own car (an admin's: any car), checks
    in the booking that waits for it with ``method=plate``."""
    data = await image.read(settings.plate_max_megabytes * 1024 * 1024 + 1)
    result = recognize(data, settings, expected=user.plate_number)
    reading = result.reading
    status, booking, error_key, error_params = "not_asked", None, None, {}
    if reading.plate is None:
        status = "unreadable"
    elif check_in:
        try:
            outcome = check_in_by_plate(service, user, reading.plate, service.clock.now())
            status, booking = outcome.status, outcome.booking
        except AppError as error:
            service.session.rollback()
            status, error_key, error_params = "check_in_failed", str(error.key), error.params
    region = (
        Region(**dict(zip(("x", "y", "width", "height"), result.box, strict=True)))
        if (result.box)
        else None
    )
    return RecognizeOut(
        plate=reading.plate,
        confidence=reading.confidence,
        method=reading.method,
        simulated=result.simulated,
        raw_text=reading.raw_text,
        region=region,
        status=status,
        booking=_to_out(service, [booking])[0] if booking else None,
        error_key=error_key,
        error_params=error_params,
        explanation=explain(reading.method, reading.plate, reading.confidence, status, booking),
    )


def explain(method: str, plate: str | None, confidence: float, status: str, booking) -> Explanation:
    share = f"{confidence:.0%}"
    if plate is None:
        ka = ["ნომერი ვერ წავიკითხე: გადაიღეთ უფრო ახლოდან და პირდაპირ."]
        en = ["No plate could be read: take the photo closer and straight on."]
    elif method == "easyocr":
        ka = [f"EasyOCR-მა (გაწვრთნილმა ნეირონულმა ქსელმა) წაიკითხა {plate}, სანდოობა {share}."]
        en = [f"EasyOCR, a pretrained neural network, read {plate} with {share} confidence."]
    elif method == "cnn":
        ka = [f"ჩვენმა CNN-მა 7 სიმბოლო სათითაოდ ამოიცნო: {plate}, სანდოობა {share}."]
        en = [f"Our CNN recognized the 7 characters one by one: {plate}, {share} confidence."]
    else:
        ka = [f"სიმულაცია: ნამდვილი OCR არ არის, ამიტომ ნომერი {plate} სურათის მონაცემებიდანაა."]
        en = [f"Simulated: no real OCR is available, so {plate} comes from the picture's data."]
    if status == "checked_in" and booking is not None:
        ka.append("ჯავშანზე რეგისტრაცია გაკეთდა.")
        en.append("The booking is checked in.")
    elif status == "no_booking":
        ka.append("ამ მანქანისთვის თქვენი ჯავშანი არ ელოდება რეგისტრაციას.")
        en.append("No booking of yours waits for this car.")
    return Explanation(ka=" ".join(ka), en=" ".join(en))


@router.get(
    "/sample-plate",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}, **error_responses(401)},
)
def sample_plate(user: CurrentUser) -> Response:
    """A synthetic photo of the caller's own plate, for trying the recognition (simulated)."""
    image = render_scene(user.plate_number, Random(user.id))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=90, comment=user.plate_number.encode())
    return Response(buffer.getvalue(), media_type="image/jpeg")
