"""API errors. The body carries an i18n key that the frontend translates, never a sentence.

    {"detail": "errors.check_in_too_early", "params": {"minutes": 15}}

Every key must exist in ``frontend/src/locales/*.json`` (checked by a test).
"""

from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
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
    SPOT_TAKEN = "errors.spot_taken"
    BOOKING_WRONG_STATUS = "errors.booking_wrong_status"
    CHECK_IN_TOO_EARLY = "errors.check_in_too_early"
    CHECK_IN_TOO_LATE = "errors.check_in_too_late"
    SPOT_OCCUPIED = "errors.spot_occupied"
    INVALID_QR = "errors.invalid_qr"
    EXTEND_CONFLICT = "errors.extend_conflict"
    NO_FREE_SPOT = "errors.no_free_spot"
    # Search
    ENTRANCE_NOT_FOUND = "errors.entrance_not_found"
    NO_MATCHING_SPOT = "errors.no_matching_spot"


class ErrorResponse(BaseModel):
    detail: ErrorKey = Field(description="i18n key of the message")
    params: dict[str, Any] = Field(default_factory=dict, description="Values for the message")


class AppError(Exception):
    def __init__(self, status: int, key: ErrorKey, **params: Any) -> None:
        super().__init__(key.value)
        self.status = status
        self.key = key
        self.params = params


def error_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """Document error bodies in /docs."""
    return {status: {"model": ErrorResponse} for status in statuses}


def _response(
    status: int, key: ErrorKey, params: dict[str, Any], headers: Any = None
) -> JSONResponse:
    body = ErrorResponse(detail=key, params=params).model_dump(mode="json")
    return JSONResponse(body, status_code=status, headers=headers)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
        return _response(exc.status, exc.key, exc.params, headers)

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
