"""API errors. The body carries an i18n key that the frontend translates, never a sentence.

    {"detail": "errors.check_in_too_early", "params": {"minutes": 15}}

Every key must exist in ``frontend/src/locales/*.json`` (checked by a test).
"""

from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, SerializeAsAny
from sqlalchemy.exc import DataError
from starlette.exceptions import HTTPException


class ErrorKey(StrEnum):
    # Generic
    VALIDATION = "errors.validation"
    NOT_AUTHENTICATED = "errors.not_authenticated"
    NOT_FOUND = "errors.not_found"
    REQUEST_FAILED = "errors.request_failed"
    SERVER = "errors.server"
    # Lookups
    USER_NOT_FOUND = "errors.user_not_found"
    ZONE_NOT_FOUND = "errors.zone_not_found"
    SPOT_NOT_FOUND = "errors.spot_not_found"
    BOOKING_NOT_FOUND = "errors.booking_not_found"
    # Booking rules
    START_IN_PAST = "errors.start_in_past"
    END_BEFORE_START = "errors.end_before_start"
    MAX_DURATION = "errors.max_duration"
    ACTIVE_BOOKING_EXISTS = "errors.active_booking_exists"
    SPOT_TYPE_NOT_ALLOWED = "errors.spot_type_not_allowed"
    DAILY_LIMIT = "errors.daily_limit"
    LOW_TRUST_IN_PEAK = "errors.low_trust_in_peak"
    SPOT_TAKEN = "errors.spot_taken"
    BOOKING_WRONG_STATUS = "errors.booking_wrong_status"
    CHECK_IN_TOO_EARLY = "errors.check_in_too_early"
    CHECK_IN_TOO_LATE = "errors.check_in_too_late"
    SPOT_OCCUPIED = "errors.spot_occupied"
    INVALID_QR = "errors.invalid_qr"
    INVALID_IMAGE = "errors.invalid_image"
    IMAGE_TOO_LARGE = "errors.image_too_large"
    EXTEND_CONFLICT = "errors.extend_conflict"
    NO_FREE_SPOT = "errors.no_free_spot"
    LECTURE_NOT_FOUND = "errors.lecture_not_found"
    TOO_MANY_LECTURES = "errors.too_many_lectures"
    # Search
    ENTRANCE_NOT_FOUND = "errors.entrance_not_found"
    NO_MATCHING_SPOT = "errors.no_matching_spot"
    # Access, prices and payments
    INVALID_CREDENTIALS = "errors.invalid_credentials"
    ADMIN_ONLY = "errors.admin_only"
    VIP_PREPAY_REQUIRED = "errors.vip_prepay_required"
    NOTHING_TO_PAY = "errors.nothing_to_pay"
    TARIFF_GAP = "errors.tariff_gap"
    TARIFF_OVERLAP = "errors.tariff_overlap"
    # Simulation
    SIMULATION_RUNNING = "errors.simulation_running"
    # Machine learning
    MODELS_NOT_TRAINED = "errors.models_not_trained"


class ErrorResponse(BaseModel):
    detail: ErrorKey = Field(description="i18n key of the message")
    params: dict[str, Any] = Field(default_factory=dict, description="Values for the message")
    decision: SerializeAsAny[BaseModel] | None = Field(
        None, description="How the booking rules were judged, if one of them forbids this"
    )


class AppError(Exception):
    def __init__(
        self, status: int, key: ErrorKey, *, decision: BaseModel | None = None, **params: Any
    ) -> None:
        super().__init__(key.value)
        self.status = status
        self.key = key
        self.params = params
        self.decision = decision


def error_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """Document error bodies in /docs."""
    return {status: {"model": ErrorResponse} for status in statuses}


def _response(
    status: int,
    key: ErrorKey,
    params: dict[str, Any],
    headers: Any = None,
    decision: BaseModel | None = None,
) -> JSONResponse:
    error = ErrorResponse(detail=key, params=params, decision=decision)
    body = error.model_dump(mode="json", exclude_none=True)
    return JSONResponse(body, status_code=status, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
        return _response(exc.status, exc.key, exc.params, headers, exc.decision)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(str(p) for p in e["loc"][1:]) for e in exc.errors()} - {""})
        return _response(422, ErrorKey.VALIDATION, {"fields": ", ".join(fields)})

    @app.exception_handler(DataError)
    async def data_error(_: Request, exc: DataError) -> JSONResponse:
        # E.g. an id that does not fit the column type.
        return _response(422, ErrorKey.VALIDATION, {"fields": ""})

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        key = ErrorKey.NOT_FOUND if exc.status_code == 404 else ErrorKey.REQUEST_FAILED
        return _response(exc.status_code, key, {}, exc.headers)

    @app.exception_handler(Exception)
    async def server_error(_: Request, exc: Exception) -> JSONResponse:
        # Starlette logs the traceback itself.
        return _response(500, ErrorKey.SERVER, {})
