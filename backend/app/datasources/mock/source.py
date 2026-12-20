from datetime import datetime

from sqlalchemy import ColumnElement, String, and_, case, cast, exists, or_, select, true
from sqlalchemy.orm import Session, sessionmaker

from app.core.db import SessionLocal
from app.datasources.base import DataSource, OccupancySnapshot, SpotState, SpotStatus
from app.datasources.mock.config import DEFAULT_CONFIG
from app.models import Booking, BookingStatus, Event, EventType, Spot, Zone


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

    def get_demo_start(self) -> datetime:
        return DEFAULT_CONFIG.demo_start

    def get_current_occupancy(self, at: datetime) -> OccupancySnapshot:
        if at.tzinfo is None:
            raise ValueError("get_current_occupancy requires a timezone-aware datetime")

        # The latest movement on a spot tells whether a car is on it.
        last_movement = (
            select(Event.type)
            .where(
                Event.spot_id == Spot.id,
                Event.timestamp <= at,
                Event.type.in_([EventType.ENTER, EventType.EXIT, EventType.LEAVING_SOON]),
            )
            .order_by(Event.timestamp.desc(), Event.id.desc())
            .limit(1)
            .lateral()
        )
        status = case(
            (last_movement.c.type == EventType.ENTER, SpotStatus.OCCUPIED.value),
            (last_movement.c.type == EventType.LEAVING_SOON, SpotStatus.LEAVING_SOON.value),
            (_is_booked(at), SpotStatus.BOOKED.value),
            else_=SpotStatus.FREE.value,
        )
        query = (
            select(Spot.id, Spot.code, Zone.code, Spot.type, status)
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
                SpotState(spot_id, code, zone_code, spot_type, SpotStatus(value))
                for spot_id, code, zone_code, spot_type, value in rows
            ),
        )


def _is_booked(at: datetime) -> ColumnElement[bool]:
    """Whether a booking held the spot at ``at``, judged by what was known at that moment.

    ``Booking.status`` is the final outcome, so a past no-show has to count as booked until
    the moment it was released.
    """
    released_later = exists().where(
        Event.spot_id == Booking.spot_id,
        Event.type.in_([EventType.CANCEL, EventType.NO_SHOW]),
        Event.meta["booking_id"].astext == cast(Booking.id, String),
        Event.timestamp > at,
    )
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
                released_later,
            ),
        ),
    )
