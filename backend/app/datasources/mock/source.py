from collections.abc import Collection
from datetime import date, datetime, timedelta
from functools import lru_cache

from sqlalchemy import ColumnElement, String, and_, case, cast, exists, func, or_, select, true
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.datasources.base import (
    DataSource,
    OccupancySnapshot,
    SpotState,
    SpotStatus,
    TimetableLecture,
    leaving_time,
)
from app.datasources.mock.config import DEFAULT_CONFIG
from app.datasources.mock.generator import Row, build_timetables, other_timetable
from app.models import (
    LIVE_STATUSES,
    Booking,
    BookingStatus,
    Event,
    EventType,
    Lecture,
    Spot,
    User,
    Zone,
)

MOVEMENTS = (EventType.ENTER, EventType.EXIT, EventType.LEAVING_SOON)


class MockDataSource(DataSource):
    """Synthetic data source used during the mock phase.

    Replays the seeded events and bookings from the database, so bookings made in the app
    show up as well.
    """

    name = "mock"

    def __init__(self, session_factory: sessionmaker[Session] = SessionLocal) -> None:
        self._session_factory = session_factory

    def is_available(self) -> bool:
        return True

    def within(self, session_factory: sessionmaker[Session]) -> "MockDataSource":
        return MockDataSource(session_factory)

    def get_demo_start(self) -> datetime:
        return DEFAULT_CONFIG.demo_start

    def find_available_spots(
        self, spot_ids: Collection[int], start: datetime, end: datetime
    ) -> set[int]:
        """Simulated cars do not know about app bookings, so look ahead in their history.

        A spot that ``get_current_occupancy`` shows as taken at some moment in [start, end)
        is not available.
        """
        not_in_app = ~exists().where(
            cast(Booking.id, String) == Event.meta["booking_id"].astext,
            Booking.status.in_(LIVE_STATUSES),
        )
        movements = select(Event.type).where(Event.spot_id == Spot.id, not_in_app)
        parked_at_start = (
            movements.where(Event.timestamp <= start, Event.type.in_(MOVEMENTS))
            .order_by(Event.timestamp.desc(), Event.id.desc())
            .limit(1)
            .scalar_subquery()
        )
        arrives_later = movements.where(
            Event.type == EventType.ENTER, Event.timestamp > start, Event.timestamp < end
        )
        held_by_booking = exists().where(
            Booking.spot_id == Spot.id,
            func.lower(Booking.period) < end,
            or_(
                and_(
                    Booking.status == BookingStatus.CHECKED_OUT,
                    Booking.checked_out_at > start,
                ),
                and_(
                    Booking.status == BookingStatus.NO_SHOW,
                    _released_after(start),
                ),
            ),
        )
        query = select(Spot.id).where(
            Spot.id.in_(spot_ids),
            or_(parked_at_start.is_(None), parked_at_start == EventType.EXIT),
            ~arrives_later.exists(),
            ~held_by_booking,
        )
        with self._session_factory() as session:
            return set(session.scalars(query))

    def get_current_occupancy(self, at: datetime) -> OccupancySnapshot:
        if at.tzinfo is None:
            raise ValueError("get_current_occupancy requires a timezone-aware datetime")

        # The latest movement on a spot tells whether a car is on it.
        last_movement = (
            select(
                Event.type,
                Event.timestamp,
                Event.meta,
                Event.meta["booking_id"].astext.label("booking_id"),
            )
            .where(
                Event.spot_id == Spot.id,
                Event.timestamp <= at,
                Event.type.in_(MOVEMENTS),
            )
            .order_by(Event.timestamp.desc(), Event.id.desc())
            .limit(1)
            .lateral()
        )
        # When looking ahead, a parked car is gone once its booking is checked out automatically.
        buffer = timedelta(minutes=get_settings().auto_check_out_minutes)
        will_have_left = exists().where(
            cast(Booking.id, String) == last_movement.c.booking_id,
            Booking.status == BookingStatus.CHECKED_IN,
            func.upper(Booking.period) <= at - buffer,
        )
        parked = case((will_have_left, None), else_=last_movement.c.type)
        status = case(
            (parked == EventType.ENTER, SpotStatus.OCCUPIED.value),
            (parked == EventType.LEAVING_SOON, SpotStatus.LEAVING_SOON.value),
            (_is_booked(at), SpotStatus.BOOKED.value),
            else_=SpotStatus.FREE.value,
        )
        query = (
            select(
                Spot.id,
                Spot.code,
                Zone.code,
                Spot.type,
                status,
                last_movement.c.timestamp,
                last_movement.c.meta,
            )
            .join(Zone, Zone.id == Spot.zone_id)
            .outerjoin(last_movement, true())
            .where(Spot.is_active)
            .order_by(Spot.id)
        )
        with self._session_factory() as session:
            rows = session.execute(query).all()
        return OccupancySnapshot(
            at=at,
            spots=tuple(
                SpotState(
                    spot_id,
                    code,
                    zone_code,
                    spot_type,
                    SpotStatus(value),
                    leaving_time(when, meta) if value == SpotStatus.LEAVING_SOON else None,
                )
                for spot_id, code, zone_code, spot_type, value, when, meta in rows
            ),
        )

    # --- the university timetable: the seeded schedules, cancellations in the database ---

    def get_timetable(self, user_id: int) -> list[TimetableLecture]:
        """The schedule the seed generated for this user. Seeded users are recognized by their
        e-mail, so that the schedule fits the person after a new seed as well."""
        with self._session_factory() as session:
            email = session.scalar(select(User.email).where(User.id == user_id))
        rows = _seeded_by_email().get(email or "") or other_timetable(DEFAULT_CONFIG, user_id)
        return sorted(
            (
                TimetableLecture(r["weekday"], r["start_time"], r["end_time"], r["title"])
                for r in rows
            ),
            key=lambda lecture: (lecture.weekday, lecture.start_time),
        )

    def get_cancellations(
        self, lecture_ids: Collection[int], first: date, last: date
    ) -> dict[int, set[date]]:
        query = select(Lecture.id, Lecture.cancelled_dates).where(Lecture.id.in_(lecture_ids))
        with self._session_factory() as session:
            rows = session.execute(query).all()
        found = {
            lecture_id: {day for day in days or () if first <= day <= last}
            for lecture_id, days in rows
        }
        return {lecture_id: days for lecture_id, days in found.items() if days}

    def set_cancelled(self, lecture_id: int, day: date, cancelled: bool) -> bool:
        with self._session_factory() as session:
            lecture = session.get(Lecture, lecture_id, with_for_update=True)
            if lecture is None:
                return False
            days = set(lecture.cancelled_dates or ())
            days = days | {day} if cancelled else days - {day}
            lecture.cancelled_dates = sorted(days)
            session.commit()
        return True


@lru_cache(maxsize=1)
def _seeded_by_email() -> dict[str, list[Row]]:
    return build_timetables(DEFAULT_CONFIG)


def _released_after(at: datetime) -> ColumnElement[bool]:
    """Whether a cancelled or no-show booking still held its spot at ``at``."""
    return exists().where(
        Event.spot_id == Booking.spot_id,
        Event.type.in_([EventType.CANCEL, EventType.NO_SHOW]),
        Event.meta["booking_id"].astext == cast(Booking.id, String),
        Event.timestamp > at,
    )


def _is_booked(at: datetime) -> ColumnElement[bool]:
    """Whether a booking held the spot at ``at``, judged by what was known at that moment.

    ``Booking.status`` is the final outcome, so a past no-show has to count as booked until
    the moment it was released.
    """
    return exists().where(
        Booking.spot_id == Spot.id,
        Booking.period.op("@>")(cast(at, Event.timestamp.type)),
        Booking.created_at <= at,
        or_(
            Booking.status == BookingStatus.BOOKED,
            # Arrived after ``at``. A car that came and left no longer holds the spot.
            and_(
                Booking.status.in_([BookingStatus.CHECKED_IN, BookingStatus.CHECKED_OUT]),
                Booking.checked_in_at > at,
            ),
            and_(
                Booking.status.in_([BookingStatus.CANCELLED, BookingStatus.NO_SHOW]),
                _released_after(at),
            ),
        ),
    )
