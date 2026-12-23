import io
from datetime import datetime
from decimal import Decimal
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
from app.models import (
    LIVE_STATUSES,
    Booking,
    BookingStatus,
    CheckInMethod,
    PaymentStatus,
    Spot,
    SpotType,
    User,
)
from app.services import payments
from app.services.bookings import BookingService
from app.services.pricing import Cost, price_stay
from app.services.punctuality import Arrival, Departure, arrival_of, departure_of
from app.services.tariffs import charges_of, load_prices

router = APIRouter(prefix="/bookings", tags=["bookings"], responses=error_responses(401))


class BookingCreate(BaseModel):
    spot_id: int
    start: AwareDatetime
    end: AwareDatetime
    prepay: bool = Field(
        False, description="Pay the estimate now (simulated); needed for VIP spots by non-members"
    )


class CheckInRequest(BaseModel):
    method: CheckInMethod
    qr_token: str | None = Field(None, description="Content of the scanned QR code; verified")


class ExtendRequest(BaseModel):
    minutes: int = Field(ge=1, le=1440)


class LeavingSoonRequest(BaseModel):
    minutes: Literal[5, 10, 15, 20]


class PaymentOut(BaseModel):
    """A simulated payment; there is no card behind it."""

    id: int
    amount: Decimal
    status: PaymentStatus
    is_prepayment: bool
    created_at: datetime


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
    spot_type: SpotType
    arrival: Arrival | None = Field(description="Check-in against the booked start")
    departure: Departure | None = Field(description="Check-out against the booked end")
    estimated_cost: Cost | None = Field(description="While the booking is live: if on time")
    final_cost: Cost | None = Field(description="Once it is over, from the real stay")
    paid: Decimal = Field(description="Paid minus refunded")
    due: Decimal = Field(description="Still to pay; only after the booking is over")
    payments: list[PaymentOut]


class QuoteOut(BaseModel):
    spot_type: SpotType
    cost: Cost


class PaymentResult(BaseModel):
    payment: PaymentOut
    booking: BookingOut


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
    session, settings = service.session, service.settings
    spot_ids = {b.spot_id for b in bookings}
    rows = session.execute(select(Spot.id, Spot.code, Spot.type).where(Spot.id.in_(spot_ids)))
    spots = {spot_id: (code, kind) for spot_id, code, kind in rows}
    leaving = service.leaving_times(bookings)
    paid_by = payments.payments_of(session, [b.id for b in bookings])
    prices = load_prices(session) if any(b.status in LIVE_STATUSES for b in bookings) else None
    tz = service.clock.tz

    def local(moment: datetime | None) -> datetime | None:
        return moment.astimezone(tz) if moment else None

    def estimate(b: Booking) -> Cost | None:
        if prices is None or b.status not in LIVE_STATUSES:
            return None
        start, end = b.period.lower, b.period.upper
        return price_stay(prices, spots[b.spot_id][1], start, end, end, charges_of(settings))

    return [
        BookingOut(
            id=b.id,
            spot_id=b.spot_id,
            spot_code=spots[b.spot_id][0],
            start=local(b.period.lower),
            end=local(b.period.upper),
            status=b.status,
            created_at=local(b.created_at),
            check_in_deadline=local(b.check_in_deadline),
            checked_in_at=local(b.checked_in_at),
            checked_out_at=local(b.checked_out_at),
            check_in_method=b.check_in_method,
            leaving_at=local(leaving.get(b.id)),
            spot_type=spots[b.spot_id][1],
            arrival=arrival_of(b, settings),
            departure=departure_of(b, settings),
            estimated_cost=estimate(b),
            final_cost=Cost.model_validate(b.cost_breakdown) if b.cost_breakdown else None,
            paid=payments.net_paid(paid_by[b.id]),
            due=payments.due(b, paid_by[b.id]),
            payments=[
                PaymentOut(
                    id=p.id,
                    amount=p.amount,
                    status=p.status,
                    is_prepayment=p.is_prepayment,
                    created_at=local(p.created_at),
                )
                for p in paid_by[b.id]
            ],
        )
        for b in bookings
    ]


@router.post(
    "", response_model=BookingOut, status_code=201, responses=error_responses(403, 404, 409, 422)
)
def create_booking(body: BookingCreate, user: CurrentUser, service: ServiceDep) -> BookingOut:
    """Book a spot. 409 `errors.spot_taken` if somebody else has it at that time."""
    booking = service.create(user, body.spot_id, body.start, body.end, body.prepay)
    return _to_out(service, [booking])[0]


@router.get("/quote", response_model=QuoteOut, responses=error_responses(404, 422))
def quote(spot_id: int, start: AwareDatetime, end: AwareDatetime, service: ServiceDep) -> QuoteOut:
    """The estimated cost of booking this spot, before confirming. No login needed."""
    spot = service.session.get(Spot, spot_id)
    if spot is None or not spot.is_active:
        raise AppError(404, ErrorKey.SPOT_NOT_FOUND)
    return QuoteOut(spot_type=spot.type, cost=service.quote(spot.type, start, end))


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


@router.post("/{booking_id}/pay", response_model=PaymentResult, responses=error_responses(404, 409))
def pay(booking_id: int, user: CurrentUser, service: ServiceDep) -> PaymentResult:
    """Pay what is due (simulated: always succeeds, no card data is sent or stored)."""
    payment = service.pay(user, booking_id)
    booking = _to_out(service, [service.get_own(user, booking_id)])[0]
    (shown,) = [p for p in booking.payments if p.id == payment.id]
    return PaymentResult(payment=shown, booking=booking)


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
