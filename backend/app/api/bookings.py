import io
from datetime import datetime
from typing import Annotated, Literal

import segno
from fastapi import APIRouter, Depends, Query, Response
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.knowledge import knowledge_base
from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.security import CurrentUser, create_qr_token
from app.datasources import DataSource, get_data_source
from app.models import LIVE_STATUSES, Booking, BookingStatus, CheckInMethod, Spot, User
from app.services.bookings import BookingService

router = APIRouter(prefix="/bookings", tags=["bookings"], responses=error_responses(401))


class BookingCreate(BaseModel):
    spot_id: int
    start: AwareDatetime
    end: AwareDatetime


class CheckInRequest(BaseModel):
    method: CheckInMethod
    qr_token: str | None = Field(None, description="Content of the scanned QR code; verified")


class ExtendRequest(BaseModel):
    minutes: int = Field(ge=1, le=1440)


class LeavingSoonRequest(BaseModel):
    minutes: Literal[5, 10, 15, 20]


class BookingOut(BaseModel):
    id: int
    spot_id: int
    spot_code: str
    start: datetime = Field(description="Moves to the check-in time after an early check-in")
    end: datetime
    status: BookingStatus
    created_at: datetime
    check_in_deadline: datetime | None = Field(description="Becomes a no-show at this moment")
    checked_in_at: datetime | None
    checked_out_at: datetime | None
    check_in_method: CheckInMethod | None
    leaving_at: datetime | None = Field(description="Announced with leaving-soon")


class BookingRules(BaseModel):
    """What the booking form checks before it asks the server."""

    max_hours: int
    start_tolerance_minutes: int
    check_in_early_minutes: int
    free_cancel_minutes: int = Field(description="A later cancellation costs trust points")


class QrTokenOut(BaseModel):
    token: str


def get_booking_service(
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> BookingService:
    return BookingService(session, source, clock, settings)


ServiceDep = Annotated[BookingService, Depends(get_booking_service)]


def _to_out(service: BookingService, bookings: list[Booking]) -> list[BookingOut]:
    spot_ids = {b.spot_id for b in bookings}
    rows = service.session.execute(select(Spot.id, Spot.code).where(Spot.id.in_(spot_ids)))
    codes = {spot_id: code for spot_id, code in rows}
    leaving = service.leaving_times(bookings)
    tz = service.clock.tz

    def local(moment: datetime | None) -> datetime | None:
        return moment.astimezone(tz) if moment else None

    return [
        BookingOut(
            id=b.id,
            spot_id=b.spot_id,
            spot_code=codes[b.spot_id],
            start=local(b.period.lower),
            end=local(b.period.upper),
            status=b.status,
            created_at=local(b.created_at),
            check_in_deadline=local(b.check_in_deadline),
            checked_in_at=local(b.checked_in_at),
            checked_out_at=local(b.checked_out_at),
            check_in_method=b.check_in_method,
            leaving_at=local(leaving.get(b.id)),
        )
        for b in bookings
    ]


@router.post(
    "", response_model=BookingOut, status_code=201, responses=error_responses(403, 404, 409, 422)
)
def create_booking(body: BookingCreate, user: CurrentUser, service: ServiceDep) -> BookingOut:
    """Book a spot. 409 `errors.spot_taken` if somebody else has it at that time."""
    return _to_out(service, [service.create(user, body.spot_id, body.start, body.end)])[0]


@router.get("/rules", response_model=BookingRules)
def booking_rules(settings: Annotated[Settings, Depends(get_settings)]) -> BookingRules:
    return BookingRules(
        max_hours=settings.booking_max_hours,
        start_tolerance_minutes=settings.booking_start_tolerance_minutes,
        check_in_early_minutes=settings.check_in_early_minutes,
        free_cancel_minutes=knowledge_base().parameters["free_cancel_minutes"].value,
    )


@router.get("/me", response_model=list[BookingOut])
def my_bookings(
    user: CurrentUser,
    service: ServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[BookingOut]:
    """Own bookings, newest first."""
    return _to_out(service, service.list_for(user, limit))


@router.delete("/{booking_id}", response_model=BookingOut, responses=error_responses(404, 409))
def cancel_booking(booking_id: int, user: CurrentUser, service: ServiceDep) -> BookingOut:
    """Cancel a booking before check-in."""
    return _to_out(service, [service.cancel(user, booking_id)])[0]


@router.post(
    "/{booking_id}/check-in", response_model=BookingOut, responses=error_responses(404, 409, 422)
)
def check_in(
    booking_id: int, body: CheckInRequest, user: CurrentUser, service: ServiceDep
) -> BookingOut:
    """Allowed from 15 minutes before the start until the check-in deadline."""
    return _to_out(service, [service.check_in(user, booking_id, body.method, body.qr_token)])[0]


@router.post(
    "/{booking_id}/check-out", response_model=BookingOut, responses=error_responses(404, 409)
)
def check_out(booking_id: int, user: CurrentUser, service: ServiceDep) -> BookingOut:
    return _to_out(service, [service.check_out(user, booking_id)])[0]


@router.post(
    "/{booking_id}/extend", response_model=BookingOut, responses=error_responses(404, 409, 422)
)
def extend_booking(
    booking_id: int, body: ExtendRequest, user: CurrentUser, service: ServiceDep
) -> BookingOut:
    """Move the end. Before check-in this also renews the time left to check in."""
    return _to_out(service, [service.extend(user, booking_id, body.minutes)])[0]


@router.post(
    "/{booking_id}/leaving-soon",
    response_model=BookingOut,
    responses=error_responses(404, 409, 422),
)
def leaving_soon(
    booking_id: int, body: LeavingSoonRequest, user: CurrentUser, service: ServiceDep
) -> BookingOut:
    """Tell everybody that this parked car leaves soon. Extending the booking takes it back."""
    return _to_out(service, [service.announce_leaving(user, booking_id, body.minutes)])[0]


def _own_qr_token(booking_id: int, user: User, service: BookingService) -> str:
    booking = service.get_own(user, booking_id)
    if booking.status not in LIVE_STATUSES:
        raise AppError(409, ErrorKey.BOOKING_WRONG_STATUS)
    return create_qr_token(booking.id)


@router.get(
    "/{booking_id}/qr-token", response_model=QrTokenOut, responses=error_responses(404, 409)
)
def booking_qr_token(booking_id: int, user: CurrentUser, service: ServiceDep) -> QrTokenOut:
    """The content of the QR code, for the "Simulate scan" button."""
    return QrTokenOut(token=_own_qr_token(booking_id, user, service))


@router.get(
    "/{booking_id}/qr",
    response_class=Response,
    responses={200: {"content": {"image/svg+xml": {}}}, **error_responses(404, 409)},
)
def booking_qr(booking_id: int, user: CurrentUser, service: ServiceDep) -> Response:
    """QR code (SVG) with a signed token that identifies the booking."""
    token = _own_qr_token(booking_id, user, service)
    svg = io.BytesIO()
    # Always dark on white with a margin, so it scans in the dark theme too.
    segno.make(token, error="m", micro=False).save(
        svg, kind="svg", scale=4, dark="#000", light="#fff"
    )
    return Response(
        svg.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"}
    )
