"""Booking life cycle: book, check in, extend, check out, cancel.

Locking: every change first locks the spot row and then the booking row, so requests for one
spot run one after another and cannot deadlock. The exclusion constraint in the database
remains the final authority on double bookings.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta

from psycopg.errors import ExclusionViolation
from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.clock import VirtualClock
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.core.security import is_valid_qr_token
from app.datasources import DataSource
from app.models import (
    LIVE_STATUSES,
    Booking,
    BookingStatus,
    CheckInMethod,
    Event,
    EventType,
    Spot,
    SpotType,
    User,
    UserRole,
)

#: Who may book which spots. EV spots are open to everyone for now, because we do not know
#: which users drive an electric car.
ALLOWED_SPOT_TYPES: dict[UserRole, frozenset[SpotType]] = {
    UserRole.STUDENT: frozenset({SpotType.REGULAR, SpotType.EV}),
    UserRole.STAFF: frozenset({SpotType.REGULAR, SpotType.EV, SpotType.STAFF}),
    UserRole.DISABLED: frozenset({SpotType.REGULAR, SpotType.EV, SpotType.DISABLED}),
    UserRole.ADMIN: frozenset({SpotType.REGULAR, SpotType.EV, SpotType.STAFF}),
}


def add_event(
    session: Session, kind: EventType, booking: Booking, when: datetime, **meta: object
) -> None:
    session.add(
        Event(
            spot_id=booking.spot_id,
            user_id=booking.user_id,
            type=kind,
            timestamp=when,
            meta={"booking_id": booking.id, **meta},
        )
    )


def finish(session: Session, booking: Booking, when: datetime, **meta: object) -> None:
    """Check a booking out. The exit never precedes the entry, even if the clock went back."""
    when = max(when, booking.checked_in_at)
    booking.status = BookingStatus.CHECKED_OUT
    booking.checked_out_at = when
    add_event(session, EventType.EXIT, booking, when, **meta)


class BookingService:
    def __init__(
        self, session: Session, source: DataSource, clock: VirtualClock, settings: Settings
    ) -> None:
        self.session = session
        self.source = source
        self.clock = clock
        self.settings = settings

    # --- queries ---

    def list_for(self, user: User, limit: int) -> list[Booking]:
        """Live bookings and history, newest first.

        The seeded history reaches beyond the demo clock, so finished visits are shown only
        once the clock has passed them.
        """
        now = self.clock.now()
        grace = timedelta(minutes=self.settings.no_show_grace_minutes)
        query = (
            select(Booking)
            .where(
                Booking.user_id == user.id,
                or_(
                    Booking.status.in_(LIVE_STATUSES),
                    Booking.checked_out_at <= now,
                    and_(
                        Booking.status == BookingStatus.NO_SHOW,
                        func.lower(Booking.period) <= now - grace,
                    ),
                    and_(Booking.status == BookingStatus.CANCELLED, Booking.created_at <= now),
                ),
            )
            .order_by(func.lower(Booking.period).desc(), Booking.id.desc())
            .limit(limit)
        )
        return list(self.session.scalars(query))

    def get_own(self, user: User, booking_id: int) -> Booking:
        booking = self.session.scalar(
            select(Booking).where(Booking.id == booking_id, Booking.user_id == user.id)
        )
        if booking is None:
            raise AppError(404, ErrorKey.BOOKING_NOT_FOUND)
        return booking

    # --- changes ---

    def create(self, user: User, spot_id: int, start: datetime, end: datetime) -> Booking:
        now = self.clock.now()
        if start < now - timedelta(minutes=self.settings.booking_start_tolerance_minutes):
            raise AppError(422, ErrorKey.START_IN_PAST)
        if end <= start:
            raise AppError(422, ErrorKey.END_BEFORE_START)
        self._check_duration(start, end)

        available = self._ask_source(spot_id, start, end)
        # Serialises requests of one user, so parallel ones cannot both pass the check below.
        self.session.execute(
            select(User.id).where(User.id == user.id).with_for_update(key_share=True)
        )
        spot = self._lock_spot(spot_id)
        if spot is None or not spot.is_active:
            raise AppError(404, ErrorKey.SPOT_NOT_FOUND)
        if spot.type not in ALLOWED_SPOT_TYPES[user.role]:
            raise AppError(403, ErrorKey.SPOT_TYPE_NOT_ALLOWED)
        has_live_booking = select(Booking.id).where(
            Booking.user_id == user.id, Booking.status.in_(LIVE_STATUSES)
        )
        if self.session.scalar(has_live_booking.limit(1)) is not None:
            raise AppError(409, ErrorKey.ACTIVE_BOOKING_EXISTS)
        if not available:
            raise AppError(409, ErrorKey.SPOT_TAKEN)

        booking = Booking(
            user_id=user.id,
            spot_id=spot_id,
            period=Range(start, end, bounds="[)"),
            status=BookingStatus.BOOKED,
            created_at=now,
            check_in_deadline=self._check_in_deadline(start, end, now),
        )
        self.session.add(booking)
        with self._overlap_means(ErrorKey.SPOT_TAKEN):
            self.session.commit()
        return booking

    def cancel(self, user: User, booking_id: int) -> Booking:
        booking = self._lock(self.get_own(user, booking_id))
        self._require_status(booking, BookingStatus.BOOKED)
        booking.status = BookingStatus.CANCELLED
        add_event(self.session, EventType.CANCEL, booking, self.clock.now())
        self.session.commit()
        return booking

    def check_in(
        self, user: User, booking_id: int, method: CheckInMethod, qr_token: str | None = None
    ) -> Booking:
        booking = self.get_own(user, booking_id)
        now = self.clock.now()
        start = booking.period.lower
        spot_is_free = now >= start or self._ask_source(booking.spot_id, now, start)

        booking = self._lock(booking)
        start, end = booking.period.lower, booking.period.upper
        early = self.settings.check_in_early_minutes
        self._require_status(booking, BookingStatus.BOOKED)
        if qr_token is not None and not is_valid_qr_token(qr_token, booking.id):
            raise AppError(422, ErrorKey.INVALID_QR)
        if now < start - timedelta(minutes=early):
            raise AppError(409, ErrorKey.CHECK_IN_TOO_EARLY, minutes=early)
        if now >= booking.check_in_deadline:
            raise AppError(409, ErrorKey.CHECK_IN_TOO_LATE)
        if not spot_is_free:
            raise AppError(409, ErrorKey.SPOT_OCCUPIED)

        # This driver is at the spot, so whoever overstayed there has left without checking out.
        overstayed = self.session.scalars(
            select(Booking)
            .where(
                Booking.spot_id == booking.spot_id,
                Booking.status == BookingStatus.CHECKED_IN,
                func.upper(Booking.period) <= now,
            )
            .with_for_update()
        )
        for other in overstayed.all():
            finish(self.session, other, now, auto=True)
        self.session.flush()

        booking.status = BookingStatus.CHECKED_IN
        booking.checked_in_at = now
        booking.check_in_method = method
        if now < start:
            # The car is already here. If the previous booking is still running, the
            # constraint refuses the earlier start.
            booking.period = Range(now, end, bounds="[)")
        with self._overlap_means(ErrorKey.SPOT_OCCUPIED):
            self.session.flush()
        add_event(self.session, EventType.ENTER, booking, now)
        self.session.commit()
        return booking

    def check_out(self, user: User, booking_id: int) -> Booking:
        booking = self._lock(self.get_own(user, booking_id))
        self._require_status(booking, BookingStatus.CHECKED_IN)
        finish(self.session, booking, self.clock.now())
        self.session.commit()
        return booking

    def extend(self, user: User, booking_id: int, minutes: int) -> Booking:
        booking = self.get_own(user, booking_id)
        old_end = booking.period.upper
        new_end = old_end + timedelta(minutes=minutes)
        self._check_duration(booking.period.lower, new_end)
        available = self._ask_source(booking.spot_id, old_end, new_end)

        booking = self._lock(booking)
        now = self.clock.now()
        self._require_status(booking, *LIVE_STATUSES)
        if booking.period.upper != old_end:
            # Extended by a parallel request (double click): do not add the time twice.
            raise AppError(409, ErrorKey.EXTEND_CONFLICT)
        if booking.status == BookingStatus.BOOKED:
            if now >= booking.check_in_deadline:
                raise AppError(409, ErrorKey.CHECK_IN_TOO_LATE)
            # The driver is still coming, so give them a new grace period and reminder.
            deadline = self._check_in_deadline(booking.period.lower, new_end, now)
            if deadline > booking.check_in_deadline:
                booking.check_in_deadline = deadline
                booking.reminder_sent_at = None
        if not available:
            raise AppError(409, ErrorKey.EXTEND_CONFLICT)
        booking.period = Range(booking.period.lower, new_end, bounds="[)")
        with self._overlap_means(ErrorKey.EXTEND_CONFLICT):
            self.session.commit()
        return booking

    # --- helpers ---

    def _check_duration(self, start: datetime, end: datetime) -> None:
        hours = self.settings.booking_max_hours
        if end - start > timedelta(hours=hours):
            raise AppError(422, ErrorKey.MAX_DURATION, hours=hours)

    def _check_in_deadline(self, start: datetime, end: datetime, now: datetime) -> datetime:
        grace = timedelta(minutes=self.settings.no_show_grace_minutes)
        return min(max(start, now) + grace, end)

    def _ask_source(self, spot_id: int, start: datetime, end: datetime) -> bool:
        # End our read transaction first: the source may need a database connection of its own,
        # and holding two per request could exhaust the pool.
        self.session.commit()
        return self.source.is_spot_available(spot_id, start, end)

    def _lock_spot(self, spot_id: int) -> Spot | None:
        return self.session.scalar(
            select(Spot).where(Spot.id == spot_id).with_for_update(key_share=True)
        )

    def _lock(self, booking: Booking) -> Booking:
        """Lock the spot and the booking, and reload the booking's current state."""
        self._lock_spot(booking.spot_id)
        return self.session.scalars(
            select(Booking)
            .where(Booking.id == booking.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).one()

    @staticmethod
    def _require_status(booking: Booking, *allowed: BookingStatus) -> None:
        if booking.status not in allowed:
            raise AppError(409, ErrorKey.BOOKING_WRONG_STATUS)

    @contextmanager
    def _overlap_means(self, key: ErrorKey) -> Iterator[None]:
        """Turn a violation of the exclusion constraint into a 409 with this key."""
        try:
            yield
        except IntegrityError as exc:
            self.session.rollback()
            if isinstance(exc.orig, ExclusionViolation):
                raise AppError(409, key) from exc
            raise
