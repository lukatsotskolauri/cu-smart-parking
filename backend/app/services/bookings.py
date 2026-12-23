"""Booking life cycle: book, check in, extend, announce leaving, check out, cancel, pay.

Locking: every change locks the user, then the spot, then the booking, so requests for one
spot run one after another and cannot deadlock. The exclusion constraint in the database
remains the final authority on double bookings.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta

from psycopg.errors import ExclusionViolation
from sqlalchemy import ColumnElement, and_, delete, func, or_, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.knowledge import decide_booking
from app.core.clock import VirtualClock
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.core.security import is_valid_qr_token
from app.datasources import DataSource, leaving_time
from app.models import (
    LIVE_STATUSES,
    Booking,
    BookingStatus,
    CheckInMethod,
    Event,
    EventType,
    Payment,
    Spot,
    SpotType,
    User,
)
from app.services import payments
from app.services.pricing import Cost, PriceList, no_show_cost, nothing, price_stay
from app.services.punctuality import minutes_between
from app.services.rules import apply_trust_rules, booking_facts
from app.services.tariffs import charges_of, load_prices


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


def estimated_cost(
    prices: PriceList, spot_type: SpotType, booking: Booking, settings: Settings
) -> Cost | None:
    """The cost of a live booking, if the driver comes and leaves on time."""
    if booking.status not in LIVE_STATUSES:
        return None
    start, end = booking.period.lower, booking.period.upper
    return price_stay(prices, spot_type, start, end, end, charges_of(settings))


def finish(
    session: Session, booking: Booking, when: datetime, settings: Settings, **meta: object
) -> None:
    """Check a booking out and fix its cost. The exit never precedes the entry, even if the
    clock went back."""
    when = max(when, booking.checked_in_at)
    booking.status = BookingStatus.CHECKED_OUT
    booking.checked_out_at = when
    booking.departure_delta_minutes = minutes_between(when, booking.period.upper)
    add_event(session, EventType.EXIT, booking, when, **meta)
    spot_type = session.get_one(Spot, booking.spot_id).type
    cost = price_stay(
        load_prices(session),
        spot_type,
        booking.checked_in_at,
        when,
        booking.period.upper,
        charges_of(settings),
    )
    payments.settle(session, booking, cost, when)


def mark_no_show(session: Session, booking: Booking, settings: Settings) -> None:
    """The caller judges the trust score and adds the event."""
    booking.status = BookingStatus.NO_SHOW
    payments.settle(session, booking, no_show_cost(charges_of(settings)), booking.check_in_deadline)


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

    def quote(self, spot_type: SpotType, start: datetime, end: datetime) -> Cost:
        """The expected cost of a booking, if the driver comes and leaves on time."""
        if end <= start:
            raise AppError(422, ErrorKey.END_BEFORE_START)
        self._check_duration(start, end)
        return price_stay(
            load_prices(self.session), spot_type, start, end, end, charges_of(self.settings)
        )

    def get_own(self, user: User, booking_id: int) -> Booking:
        booking = self.session.scalar(
            select(Booking).where(Booking.id == booking_id, Booking.user_id == user.id)
        )
        if booking is None:
            raise AppError(404, ErrorKey.BOOKING_NOT_FOUND)
        return booking

    # --- changes ---

    def create(
        self, user: User, spot_id: int, start: datetime, end: datetime, prepay: bool = False
    ) -> Booking:
        """``prepay``: the simulated payment of the estimate, which opens VIP spots to anybody."""
        now = self.clock.now()
        if start < now - timedelta(minutes=self.settings.booking_start_tolerance_minutes):
            raise AppError(422, ErrorKey.START_IN_PAST)
        if end <= start:
            raise AppError(422, ErrorKey.END_BEFORE_START)
        self._check_duration(start, end)

        available = self._ask_source(spot_id, start, end)
        # Serialises requests of one user, so parallel ones cannot both pass the rules below.
        user = self._lock_user(user.id)
        spot = self._lock_spot(spot_id)
        if spot is None or not spot.is_active:
            raise AppError(404, ErrorKey.SPOT_NOT_FOUND)
        facts = booking_facts(
            self.session, user, spot.type, start, end, now, self.settings, prepaid=prepay
        )
        decision, refused = decide_booking(facts)
        if refused:
            raise AppError(refused.status, refused.key, decision=decision, **refused.params)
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
            self.session.flush()
        if prepay:
            estimate = self.quote(spot.type, start, end).total
            if estimate > 0:
                payments.record(self.session, booking, estimate, now, prepay=True)
        self.session.commit()
        return booking

    def cancel(self, user: User, booking_id: int) -> Booking:
        booking = self._lock(self.get_own(user, booking_id))
        self._require_status(booking, BookingStatus.BOOKED)
        now = self.clock.now()
        booking.status = BookingStatus.CANCELLED
        self._add_judged_event(EventType.CANCEL, booking, now)
        payments.settle(self.session, booking, nothing(charges_of(self.settings)), now)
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
            finish(self.session, other, now, self.settings, auto=True)
        self.session.flush()

        # Before the start moves to the check-in time.
        self._add_judged_event(EventType.ENTER, booking, now)
        booking.status = BookingStatus.CHECKED_IN
        booking.checked_in_at = now
        booking.check_in_method = method
        booking.arrival_delta_minutes = minutes_between(now, start)
        if now < start:
            # The car is already here. If the previous booking is still running, the
            # constraint refuses the earlier start.
            booking.period = Range(now, end, bounds="[)")
        with self._overlap_means(ErrorKey.SPOT_OCCUPIED):
            self.session.commit()
        return booking

    def check_out(self, user: User, booking_id: int) -> Booking:
        booking = self._lock(self.get_own(user, booking_id))
        self._require_status(booking, BookingStatus.CHECKED_IN)
        finish(self.session, booking, self.clock.now(), self.settings)
        self.session.commit()
        return booking

    def pay(self, user: User, booking_id: int) -> Payment:
        """Pay what is due: the estimate before the check-in, or the rest after the booking is
        over (simulated, always succeeds)."""
        booking = self._lock(self.get_own(user, booking_id))
        spot_type = self.session.get_one(Spot, booking.spot_id).type
        estimate = estimated_cost(load_prices(self.session), spot_type, booking, self.settings)
        payment = payments.pay_due(self.session, booking, estimate, self.clock.now())
        self.session.commit()
        return payment

    def announce_leaving(self, user: User, booking_id: int, minutes: int) -> Booking:
        """The driver leaves in about this many minutes. Pressing again corrects the time."""
        booking = self._lock(self.get_own(user, booking_id))
        self._require_status(booking, BookingStatus.CHECKED_IN)
        now = max(self.clock.now(), booking.checked_in_at)
        self._withdraw_announcement(booking)
        leaving_at = (now + timedelta(minutes=minutes)).astimezone(self.clock.tz)
        add_event(
            self.session, EventType.LEAVING_SOON, booking, now, leaving_at=leaving_at.isoformat()
        )
        self.session.commit()
        return booking

    def leaving_times(self, bookings: list[Booking]) -> dict[int, datetime]:
        """By booking id, for cars that are still there and whose driver has announced it."""
        parked = [b.id for b in bookings if b.status == BookingStatus.CHECKED_IN]
        if not parked:
            return {}
        events = self.session.execute(
            select(Event.timestamp, Event.meta).where(self._is_announcement_of(parked))
        )
        return {meta["booking_id"]: leaving_time(when, meta) for when, meta in events}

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
        self._withdraw_announcement(booking)  # the driver stays after all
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

    def _add_judged_event(self, kind: EventType, booking: Booking, when: datetime) -> None:
        """An event that counts for the trust score of the driver."""
        user = self.session.get_one(User, booking.user_id)
        change = apply_trust_rules(user, booking, kind, when, self.settings)
        add_event(self.session, kind, booking, when, trust_change=change)

    @staticmethod
    def _is_announcement_of(booking_ids: list[int]) -> ColumnElement[bool]:
        spots = select(Booking.spot_id).where(Booking.id.in_(booking_ids))
        return and_(
            Event.spot_id.in_(spots),
            Event.type == EventType.LEAVING_SOON,
            Event.meta["booking_id"].astext.in_([str(n) for n in booking_ids]),
        )

    def _withdraw_announcement(self, booking: Booking) -> None:
        # Autoflush would send the new period outside of ``_overlap_means``.
        with self.session.no_autoflush:
            self.session.execute(
                delete(Event)
                .where(self._is_announcement_of([booking.id]))
                .execution_options(synchronize_session=False)
            )

    def _lock_user(self, user_id: int) -> User:
        return self.session.scalars(
            select(User)
            .where(User.id == user_id)
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        ).one()

    def _lock_spot(self, spot_id: int) -> Spot | None:
        return self.session.scalar(
            select(Spot).where(Spot.id == spot_id).with_for_update(key_share=True)
        )

    def _lock(self, booking: Booking) -> Booking:
        """Lock the user, the spot and the booking, and reload their current state."""
        self._lock_user(booking.user_id)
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
