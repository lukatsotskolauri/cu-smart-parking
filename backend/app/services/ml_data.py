"""Reads what the models of ``app.ai.ml`` and ``app.ai.neural`` learn from: hourly occupancy and
revenue per zone, the lecture calendar, and the bookings of every driver.

The database also holds the "future" of the demo clock, so everything after ``known_until`` is
hidden: cars still parked then count until that moment, and bookings closed later are left out.

AI area: Machine Learning
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.ml.clustering import DriverBooking
from app.ai.ml.features import (
    Calendar,
    LectureSlot,
    calendar_of,
    hour_starts,
    lecture_counts,
    occupancy_by_hour,
    revenue_by_hour,
)
from app.core.clock import TBILISI
from app.models import Booking, BookingStatus, Event, EventType, Lecture, Spot, SpotType, Zone
from app.services.history import load_history, load_timetable

DAY = timedelta(days=1)


@dataclass(frozen=True)
class ZoneInfo:
    code: str
    name_ka: str
    name_en: str
    capacity: int


@dataclass
class HourlyData:
    zones: list[ZoneInfo]
    hours: list[datetime]
    calendars: dict[datetime, Calendar]
    occupancy: dict[tuple[str, datetime], float]
    revenue: dict[tuple[str, datetime], float]

    @property
    def codes(self) -> list[str]:
        return [z.code for z in self.zones]


def history_span(session: Session) -> tuple[date, date] | None:
    """The first and the day after the last day with bookings."""
    first, last = session.execute(
        select(func.min(func.lower(Booking.period)), func.max(func.lower(Booking.period)))
    ).one()
    if first is None:
        return None
    return first.astimezone(TBILISI).date(), last.astimezone(TBILISI).date() + DAY


def load_zones(session: Session) -> list[ZoneInfo]:
    rows = session.execute(
        select(Zone.code, Zone.name_ka, Zone.name_en, Zone.capacity).order_by(Zone.code)
    )
    return [ZoneInfo(*row) for row in rows]


def load_calendar(session: Session, hours: list[datetime]) -> dict[datetime, Calendar]:
    slots = [
        LectureSlot(weekday, start, end, frozenset(cancelled or ()))
        for weekday, start, end, cancelled in session.execute(
            select(Lecture.weekday, Lecture.start_time, Lecture.end_time, Lecture.cancelled_dates)
        )
    ]
    holidays = load_timetable(session).days_off
    days = sorted({hour.date() for hour in hours})
    counts = lecture_counts(slots, days)
    return {hour: calendar_of(hour, counts, holidays) for hour in hours}


def load_hourly(
    session: Session, start: datetime, end: datetime, known_until: datetime | None = None
) -> HourlyData:
    """Every hour in [start, end). Occupancy and revenue only up to ``known_until``."""
    known = min(end, known_until or end)
    zones = load_zones(session)
    hours = hour_starts(start, end)
    stays = []
    for history in load_history(session, start - DAY, end):
        for visit in history.as_of(known).visits:
            stays.append((history.zone, visit.enter, visit.exit or known))
    capacities = {z.code: max(z.capacity, 1) for z in zones}
    occupancy = occupancy_by_hour(stays, capacities, hours)
    return HourlyData(
        zones=zones,
        hours=hours,
        calendars=load_calendar(session, hours),
        occupancy=occupancy,
        revenue=revenue_by_hour(_closed_bookings(session, start, known), hours),
    )


def _closed_bookings(session: Session, start: datetime, end: datetime):
    """(zone, when the final cost was fixed, final cost): at the check-out, or when the booking
    was cancelled or became a no-show."""
    closed_events = {
        int(meta["booking_id"]): when
        for meta, when in session.execute(
            select(Event.meta, Event.timestamp).where(
                Event.type.in_((EventType.CANCEL, EventType.NO_SHOW)),
                Event.timestamp >= start - DAY,
                Event.timestamp < end,
            )
        )
        if meta and meta.get("booking_id") is not None
    }
    rows = session.execute(
        select(Booking.id, Zone.code, Booking.checked_out_at, Booking.final_cost)
        .join(Spot, Spot.id == Booking.spot_id)
        .join(Zone, Zone.id == Spot.zone_id)
        .where(
            Booking.final_cost.is_not(None),
            func.upper(Booking.period) > start - DAY,
            func.lower(Booking.period) < end,
        )
    )
    for booking_id, zone, checked_out, cost in rows:
        when = checked_out or closed_events.get(booking_id)
        if when is not None and start <= when < end:
            yield zone, when.astimezone(TBILISI), float(cost)


def load_driver_bookings(session: Session, until: datetime) -> list[DriverBooking]:
    """The bookings of every driver that started before ``until``, as known then."""
    rows = session.execute(
        select(
            Booking.user_id,
            func.lower(Booking.period),
            Booking.checked_in_at,
            Booking.checked_out_at,
            Booking.status,
            Spot.type,
            Booking.arrival_delta_minutes,
        )
        .join(Spot, Spot.id == Booking.spot_id)
        .where(func.lower(Booking.period) < until)
    )

    def known(moment: datetime | None) -> datetime | None:
        return moment.astimezone(TBILISI) if moment is not None and moment <= until else None

    return [
        DriverBooking(
            user_id=user_id,
            start=start.astimezone(TBILISI),
            checked_in_at=known(checked_in),
            checked_out_at=known(checked_out),
            was_no_show=status == BookingStatus.NO_SHOW,
            on_vip_spot=spot_type == SpotType.VIP,
            arrival_delta_minutes=delta if known(checked_in) else None,
        )
        for user_id, start, checked_in, checked_out, status, spot_type, delta in rows
    ]
