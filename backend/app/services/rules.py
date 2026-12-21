"""Collects the facts for the rules in ``app.ai.logic`` and applies their effects.

AI area: Knowledge
"""

from datetime import datetime, time, timedelta

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.ai.logic import BookingFacts, TrustFacts, new_trust_score
from app.core.config import Settings
from app.models import LIVE_STATUSES, Booking, BookingStatus, EventType, SpotType, User


def is_peak(start: datetime, end: datetime, settings: Settings) -> bool:
    """Whether [start, end) touches the peak hours of a workday, in the time zone of ``start``."""
    end = end.astimezone(start.tzinfo)
    day = start.date()
    while day <= end.date():
        peak_start = datetime.combine(day, settings.peak_start, start.tzinfo)
        peak_end = datetime.combine(day, settings.peak_end, start.tzinfo)
        if day.weekday() < 5 and start < peak_end and end > peak_start:
            return True
        day += timedelta(days=1)
    return False


def booking_facts(
    session: Session,
    user: User,
    spot_type: SpotType,
    start: datetime,
    end: datetime,
    now: datetime,
    settings: Settings,
) -> BookingFacts:
    start = start.astimezone(now.tzinfo)
    midnight = datetime.combine(start.date(), time(), now.tzinfo)
    begins = func.lower(Booking.period)
    is_live = Booking.status.in_(LIVE_STATUSES)
    active, that_day = session.execute(
        select(
            func.count().filter(is_live),
            func.count().filter(
                begins >= midnight,
                begins < midnight + timedelta(days=1),
                # The seeded history reaches beyond the demo clock; that part is still unknown.
                or_(is_live, and_(Booking.status != BookingStatus.CANCELLED, begins <= now)),
            ),
        ).where(Booking.user_id == user.id)
    ).one()
    return BookingFacts(
        role=user.role,
        spot_type=spot_type,
        now=now,
        start=start,
        in_peak=is_peak(start, end, settings),
        peak_hours=f"{settings.peak_start:%H:%M}–{settings.peak_end:%H:%M}",
        trust_score=user.trust_score,
        active_bookings=active,
        bookings_that_day=that_day,
        max_per_day=settings.booking_max_per_day,
    )


def apply_trust_rules(
    user: User, booking: Booking, event: EventType, at: datetime, settings: Settings
) -> int:
    """Update the score and return the change. The caller has locked the user."""
    facts = TrustFacts(
        event=event,
        at=at,
        start=booking.period.lower,
        created_at=booking.created_at,
        grace_minutes=settings.no_show_grace_minutes,
    )
    before = user.trust_score
    user.trust_score = new_trust_score(before, facts)
    return user.trust_score - before
