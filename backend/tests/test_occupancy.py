"""MockDataSource.get_current_occupancy against a real database."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, insert, select
from sqlalchemy.dialects.postgresql import Range

from app.core.clock import TBILISI
from app.datasources import SpotStatus
from app.datasources.mock import MockDataSource
from app.datasources.mock.config import DEFAULT_CONFIG
from app.datasources.mock.seed import seed
from app.models import (
    Booking,
    BookingStatus,
    Event,
    EventType,
    Spot,
    SpotType,
    User,
    UserRole,
    Zone,
)

DAY = datetime(2026, 10, 7, tzinfo=TBILISI)


def at(hour: int, minute: int = 0) -> datetime:
    return DAY + timedelta(hours=hour, minutes=minute)


@pytest.fixture
def spot(db):
    db.add(
        Zone(id=1, code="A", name_ka="ა", name_en="A", x=0, y=0, entrance_distance_m=1, capacity=1)
    )
    db.add(
        User(
            id=1,
            full_name="ლუკა ლომიძე",
            email="luka@cu.example",
            role=UserRole.STUDENT,
            plate_number="AA-123-BB",
        )
    )
    db.flush()
    spot = Spot(id=1, zone_id=1, code="A-001", type=SpotType.REGULAR, x=0, y=0)
    db.add(spot)
    db.commit()
    return spot


def add_booking(db, status, **kwargs):
    db.add(
        Booking(
            id=1,
            user_id=1,
            spot_id=1,
            period=Range(at(9), at(12), bounds="[)"),
            status=status,
            created_at=at(8),
            **kwargs,
        )
    )


def add_event(db, kind, when, **meta):
    db.add(Event(spot_id=1, user_id=1, type=kind, timestamp=when, meta=meta))


def statuses(session_factory, *moments):
    source = MockDataSource(session_factory)
    return [source.get_current_occupancy(m).spots[0].status for m in moments]


def test_completed_visit_is_replayed(db, session_factory, spot):
    add_booking(db, BookingStatus.CHECKED_OUT, checked_in_at=at(9, 30), checked_out_at=at(11))
    add_event(db, EventType.ENTER, at(9, 30), booking_id=1)
    add_event(db, EventType.LEAVING_SOON, at(10, 45), booking_id=1)
    add_event(db, EventType.EXIT, at(11), booking_id=1)
    db.commit()
    assert statuses(session_factory, at(8, 30), at(9), at(9, 30), at(10, 45), at(11)) == [
        SpotStatus.FREE,
        SpotStatus.BOOKED,
        SpotStatus.OCCUPIED,
        SpotStatus.LEAVING_SOON,
        SpotStatus.FREE,  # left early, although the booked period has not ended
    ]


def test_no_show_holds_the_spot_until_released(db, session_factory, spot):
    add_booking(db, BookingStatus.NO_SHOW)
    add_event(db, EventType.NO_SHOW, at(9, 45), booking_id=1)
    db.commit()
    assert statuses(session_factory, at(9, 40), at(9, 45)) == [SpotStatus.BOOKED, SpotStatus.FREE]


def test_live_booking_holds_the_spot_only_during_its_period(db, session_factory, spot):
    add_booking(db, BookingStatus.BOOKED)
    db.commit()
    assert statuses(session_factory, at(8, 59), at(9), at(12)) == [
        SpotStatus.FREE,
        SpotStatus.BOOKED,
        SpotStatus.FREE,
    ]


def test_inactive_spots_are_left_out(db, session_factory, spot):
    spot.is_active = False
    db.commit()
    assert MockDataSource(session_factory).get_current_occupancy(at(9)).spots == ()


def test_naive_datetime_is_rejected(session_factory):
    with pytest.raises(ValueError):
        MockDataSource(session_factory).get_current_occupancy(DAY.replace(tzinfo=None))


def test_seeded_weekday_has_a_morning_peak(db, session_factory):
    config = replace(DEFAULT_CONFIG, history_months=1)
    counts = seed(db, config)
    assert seed(db, config) == counts  # replaces the data instead of adding to it
    assert db.scalar(select(func.count()).select_from(Event)) == counts["events"]

    source = MockDataSource(session_factory)
    wednesday = datetime(2026, 12, 16, tzinfo=TBILISI)
    parked = {
        hour: source.get_current_occupancy(wednesday + timedelta(hours=hour)).cars_parked
        for hour in range(24)
    }
    assert max(parked, key=parked.get) in (10, 11)
    assert parked[11] > 10 * max(parked[8], 1)
    assert parked[11] > 1.5 * parked[14]
    assert parked[0] == parked[23] == 0

    # Sequences continue after the seeded ids, so the app can insert new rows.
    new_id = db.scalar(
        insert(Event)
        .values(spot_id=1, type=EventType.ENTER, timestamp=wednesday, meta={})
        .returning(Event.id)
    )
    assert new_id == counts["events"] + 1
