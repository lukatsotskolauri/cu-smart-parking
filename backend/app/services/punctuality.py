"""How punctual drivers are: the check-in against the booked start, the check-out against the
booked end. Both are stored in minutes on the booking; the verdict uses the tolerance of now."""

from datetime import date, datetime, time, timedelta
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models import Booking, BookingStatus, Lot, Spot, Zone

ArrivalVerdict = Literal["early", "on_time", "late"]
DepartureVerdict = Literal["left_early", "on_time", "overstayed"]


def minutes_between(actual: datetime, planned: datetime) -> int:
    """Positive when ``actual`` is later."""
    return round((actual - planned).total_seconds() / 60)


def _side(minutes: int, tolerance: int) -> int:
    return 0 if abs(minutes) <= tolerance else (1 if minutes > 0 else -1)


def arrival_verdict(minutes: int, tolerance: int) -> ArrivalVerdict:
    return ("early", "on_time", "late")[_side(minutes, tolerance) + 1]


def departure_verdict(minutes: int, tolerance: int) -> DepartureVerdict:
    return ("left_early", "on_time", "overstayed")[_side(minutes, tolerance) + 1]


class Arrival(BaseModel):
    minutes: int = Field(description="Check-in minus the booked start; negative = early")
    verdict: ArrivalVerdict


class Departure(BaseModel):
    minutes: int = Field(description="Check-out minus the booked end; positive = overstayed")
    verdict: DepartureVerdict


def arrival_of(booking: Booking, settings: Settings) -> Arrival | None:
    minutes = booking.arrival_delta_minutes
    if minutes is None:
        return None
    return Arrival(minutes=minutes, verdict=arrival_verdict(minutes, _tolerance(settings)))


def departure_of(booking: Booking, settings: Settings) -> Departure | None:
    minutes = booking.departure_delta_minutes
    if minutes is None:
        return None
    return Departure(minutes=minutes, verdict=departure_verdict(minutes, _tolerance(settings)))


def _tolerance(settings: Settings) -> int:
    return settings.punctuality_tolerance_minutes


class LotPunctuality(BaseModel):
    lot: str
    arrivals: int
    on_time_percent: float | None
    late_arrivals: int
    no_shows: int


class PunctualityStats(BaseModel):
    day: date
    tolerance_minutes: int
    #: Check-ins of booked drivers on that day, up to now.
    arrivals: int
    early: int
    on_time: int
    late_arrivals: int
    on_time_percent: float | None = Field(description="Of the arrivals; null without any")
    average_lateness_minutes: float | None = Field(description="Of the late arrivals")
    no_shows: int
    departures: int
    overstayed: int
    by_lot: list[LotPunctuality] = Field(default_factory=list)


def punctuality_stats(
    session: Session, day: date, now: datetime, settings: Settings
) -> PunctualityStats:
    """Only what has happened by ``now``: the seeded history reaches beyond the demo clock."""
    tolerance = _tolerance(settings)
    midnight = datetime.combine(day, time(), now.tzinfo)
    next_midnight = midnight + timedelta(days=1)

    arrival = Booking.arrival_delta_minutes
    is_late = arrival > tolerance
    arrivals, early, late, lateness = session.execute(
        select(
            func.count(),
            func.count().filter(arrival < -tolerance),
            func.count().filter(is_late),
            func.avg(arrival).filter(is_late),
        ).where(
            Booking.checked_in_at >= midnight,
            Booking.checked_in_at < next_midnight,
            Booking.checked_in_at <= now,
            arrival.is_not(None),
        )
    ).one()

    departure = Booking.departure_delta_minutes
    departures, overstayed = session.execute(
        select(func.count(), func.count().filter(departure > tolerance)).where(
            Booking.checked_out_at >= midnight,
            Booking.checked_out_at < next_midnight,
            Booking.checked_out_at <= now,
            departure.is_not(None),
        )
    ).one()

    begins = func.lower(Booking.period)
    # Bookings made in the app have a deadline; the seeded ones are released after the grace.
    noticed = func.coalesce(
        Booking.check_in_deadline, begins + timedelta(minutes=settings.no_show_grace_minutes)
    )
    no_shows = session.scalar(
        select(func.count()).where(
            and_(
                Booking.status == BookingStatus.NO_SHOW,
                begins >= midnight,
                begins < next_midnight,
                noticed <= now,
            )
        )
    )

    on_time = arrivals - early - late
    by_lot = _by_lot(session, midnight, next_midnight, now, tolerance, noticed)
    return PunctualityStats(
        day=day,
        tolerance_minutes=tolerance,
        arrivals=arrivals,
        early=early,
        on_time=on_time,
        late_arrivals=late,
        on_time_percent=round(100 * on_time / arrivals, 1) if arrivals else None,
        average_lateness_minutes=round(float(lateness), 1) if lateness is not None else None,
        no_shows=no_shows,
        departures=departures,
        overstayed=overstayed,
        by_lot=by_lot,
    )


def _by_lot(session, midnight, next_midnight, now, tolerance, noticed) -> list[LotPunctuality]:
    arrival = Booking.arrival_delta_minutes
    begins = func.lower(Booking.period)
    arrived = and_(
        Booking.checked_in_at >= midnight,
        Booking.checked_in_at < next_midnight,
        Booking.checked_in_at <= now,
        arrival.is_not(None),
    )
    missed = and_(
        Booking.status == BookingStatus.NO_SHOW,
        begins >= midnight,
        begins < next_midnight,
        noticed <= now,
    )
    rows = session.execute(
        select(
            Lot.code,
            func.count(Booking.id).filter(arrived),
            func.count(Booking.id).filter(arrived, func.abs(arrival) <= tolerance),
            func.count(Booking.id).filter(arrived, arrival > tolerance),
            func.count(Booking.id).filter(missed),
        )
        .select_from(Lot)
        .join(Zone, Zone.lot_id == Lot.id)
        .join(Spot, Spot.zone_id == Zone.id)
        .outerjoin(Booking, and_(Booking.spot_id == Spot.id, or_(arrived, missed)))
        .group_by(Lot.id, Lot.code)
        .order_by(Lot.id)
    ).all()
    return [
        LotPunctuality(
            lot=code,
            arrivals=arrivals,
            on_time_percent=round(100 * on_time / arrivals, 1) if arrivals else None,
            late_arrivals=late,
            no_shows=no_shows,
        )
        for code, arrivals, on_time, late, no_shows in rows
    ]
