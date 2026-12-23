"""Reads the parking history and the timetable for the models in ``app.ai.probability``.

AI area: Uncertainty
"""

from collections import Counter, defaultdict
from collections.abc import Collection
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.probability.history import Reservation, SpotHistory, Timetable, Visit
from app.core.clock import TBILISI
from app.datasources import leaving_time
from app.models import Booking, BookingStatus, Event, EventType, Lecture, Spot, Zone


def load_history(
    session: Session, start: datetime, end: datetime, spot_ids: Collection[int] | None = None
) -> list[SpotHistory]:
    """Everything between two midnights. The end may be in the future of the demo clock, so call
    ``as_of`` before using it for a prediction."""
    spots = {
        spot_id: (code, spot_type.value)
        for spot_id, code, spot_type in session.execute(
            select(Spot.id, Zone.code, Spot.type)
            .join(Zone, Zone.id == Spot.zone_id)
            .order_by(Spot.id)
        )
        if spot_ids is None or spot_id in spot_ids
    }

    bookings = select(
        Booking.id,
        Booking.spot_id,
        Booking.user_id,
        Booking.created_at,
        func.lower(Booking.period),
        func.upper(Booking.period),
        Booking.status,
        Booking.checked_in_at,
    ).where(func.upper(Booking.period) > start, func.lower(Booking.period) < end)
    events = select(Event.spot_id, Event.type, Event.timestamp, Event.meta).where(
        Event.timestamp >= start, Event.timestamp < end
    )
    if spot_ids is not None:
        bookings = bookings.where(Booking.spot_id.in_(spot_ids))
        events = events.where(Event.spot_id.in_(spot_ids))

    visits: dict[int, list[Visit]] = defaultdict(list)
    released: dict[int, datetime] = {}
    booking_periods: dict[int, tuple[datetime, datetime]] = {}
    rows = [
        (*row[:3], *(t.astimezone(TBILISI) for t in row[3:6]), *row[6:])
        for row in session.execute(bookings)
    ]
    for booking_id, *_, booking_start, booking_end, _, _ in rows:
        booking_periods[booking_id] = booking_start, booking_end
    for spot_id, kind, when, meta in session.execute(events.order_by(Event.timestamp, Event.id)):
        when = when.astimezone(TBILISI)
        booking_id = meta.get("booking_id")
        parked = visits[spot_id]
        is_there = parked and parked[-1].exit is None
        if kind in (EventType.CANCEL, EventType.NO_SHOW):
            released[booking_id] = when
        elif kind == EventType.ENTER:
            begins, ends = booking_periods.get(booking_id, (None, None))
            parked.append(Visit(enter=when, booking_end=ends, booking_start=begins))
        elif kind == EventType.EXIT and is_there:
            parked[-1] = _change(parked[-1], exit=when)
        elif kind == EventType.LEAVING_SOON and is_there:
            parked[-1] = _change(parked[-1], announced_at=when, leaving_at=leaving_time(when, meta))

    reservations: dict[int, list[Reservation]] = defaultdict(list)
    given_up = (BookingStatus.CANCELLED, BookingStatus.NO_SHOW)
    for booking_id, spot_id, user_id, made_at, begins, ends, status, arrived in rows:
        # Without an event in this period, a cancelled booking was cancelled before it.
        closed_at = arrived or released.get(booking_id, made_at if status in given_up else None)
        reservations[spot_id].append(
            Reservation(
                user_id=user_id,
                made_at=made_at,
                start=begins,
                end=ends,
                closed_at=closed_at,
                was_no_show=status == BookingStatus.NO_SHOW,
            )
        )
    return [
        SpotHistory(
            spot_id,
            zone,
            tuple(visits[spot_id]),
            tuple(sorted(reservations[spot_id], key=lambda r: r.start)),
            spot_type=spot_type,
        )
        for spot_id, (zone, spot_type) in spots.items()
    ]


def _change(visit: Visit, **changes: datetime) -> Visit:
    return Visit(**{**vars(visit), **changes})


def load_timetable(session: Session) -> Timetable:
    ends: dict[int, set[int]] = defaultdict(set)
    lectures: Counter[int] = Counter()
    cancelled: Counter = Counter()
    rows = session.execute(select(Lecture.weekday, Lecture.end_time, Lecture.cancelled_dates))
    for weekday, end, dates in rows:
        ends[weekday].add(end.hour * 60 + end.minute)
        lectures[weekday] += 1
        cancelled.update(dates)
    return Timetable(
        ends={weekday: tuple(sorted(minutes)) for weekday, minutes in ends.items()},
        days_off=frozenset(d for d, n in cancelled.items() if n == lectures[d.weekday()]),
    )
