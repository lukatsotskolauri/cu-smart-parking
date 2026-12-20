"""Booking rules enforced by PostgreSQL itself."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError

from app.core.clock import TBILISI
from app.models import Booking, BookingStatus, Spot, SpotType, User, UserRole, Zone

NINE = datetime(2026, 10, 7, 9, 0, tzinfo=TBILISI)


def hours(start: float, end: float) -> Range[datetime]:
    return Range(NINE + timedelta(hours=start), NINE + timedelta(hours=end), bounds="[)")


@pytest.fixture
def book(db):
    zone = Zone(code="A", name_ka="ა", name_en="A", x=0, y=0, entrance_distance_m=1, capacity=2)
    user = User(
        full_name="ნინო ბერიძე",
        email="nino@cu.example",
        role=UserRole.STUDENT,
        plate_number="AA-123-BB",
    )
    db.add_all([zone, user])
    db.flush()
    spots = [
        Spot(zone_id=zone.id, code=f"A-00{n}", type=SpotType.REGULAR, x=n, y=0) for n in (1, 2)
    ]
    db.add_all(spots)
    db.flush()

    def _book(period, status=BookingStatus.BOOKED, spot=0):
        db.add(Booking(user_id=user.id, spot_id=spots[spot].id, period=period, status=status))
        db.flush()

    return _book


@pytest.mark.parametrize("existing", [BookingStatus.BOOKED, BookingStatus.CHECKED_IN])
@pytest.mark.parametrize("new", [BookingStatus.BOOKED, BookingStatus.CHECKED_IN])
def test_overlapping_booking_is_rejected(book, existing, new):
    book(hours(0, 2), existing)
    with pytest.raises(IntegrityError, match="ex_bookings_spot_period"):
        book(hours(1, 3), new)


def test_back_to_back_bookings_are_allowed(book):
    book(hours(0, 2))
    book(hours(2, 4))


def test_same_period_on_another_spot_is_allowed(book):
    book(hours(0, 2))
    book(hours(0, 2), spot=1)


@pytest.mark.parametrize(
    "status", [BookingStatus.CANCELLED, BookingStatus.NO_SHOW, BookingStatus.CHECKED_OUT]
)
def test_finished_booking_does_not_block_the_spot(book, status):
    book(hours(0, 2), status)
    book(hours(1, 3))


@pytest.mark.parametrize("period", [hours(1, 1), Range(NINE, None)])
def test_empty_or_endless_period_is_rejected(book, period):
    with pytest.raises(IntegrityError, match="ck_bookings_period"):
        book(period)
