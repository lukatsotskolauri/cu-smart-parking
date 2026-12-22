"""Background jobs, driven by the virtual clock.

A loop wakes up every ``job_interval_seconds`` of real time and handles whatever is due at the
current virtual time. Events carry the moment they were due, not the moment the loop noticed,
so the history stays correct when the demo clock jumps.
"""

import asyncio
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.clock import get_clock
from app.core.config import Settings, get_settings
from app.core.db import SessionLocal
from app.datasources import DataSource, get_data_source
from app.models import (
    Booking,
    BookingStatus,
    EventType,
    Notification,
    NotificationType,
    User,
)
from app.services.bookings import add_event, finish, mark_no_show
from app.services.rules import apply_trust_rules
from app.services.schedule import notify_cancellations

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class JobReport:
    no_shows: int
    reminders: int
    check_outs: int
    #: "Your lecture was cancelled: release the spot?"
    lecture_notices: int = 0


def run_due_jobs(
    session: Session, now: datetime, settings: Settings, source: DataSource | None = None
) -> JobReport:
    """Handle everything due at ``now``. Safe to run from several processes at once. Cancelled
    lectures need the timetable of ``source``; without it they are not looked at."""

    def lock_due(status: BookingStatus, *conditions) -> list[Booking]:
        # Bookings locked by a request right now are picked up in the next round.
        query = select(Booking).where(Booking.status == status, *conditions)
        return list(session.scalars(query.with_for_update(skip_locked=True)))

    # The driver is locked too, because a no-show changes their trust score.
    no_shows = session.execute(
        select(Booking, User)
        .join(User, User.id == Booking.user_id)
        .where(Booking.status == BookingStatus.BOOKED, Booking.check_in_deadline <= now)
        .with_for_update(of=[Booking, User], skip_locked=True, key_share=True)
        .execution_options(populate_existing=True)
    ).all()
    for booking, user in no_shows:
        deadline = booking.check_in_deadline
        mark_no_show(session, booking, settings)
        change = apply_trust_rules(user, booking, EventType.NO_SHOW, deadline, settings)
        add_event(session, EventType.NO_SHOW, booking, deadline, trust_change=change)
    session.flush()

    notice = timedelta(minutes=settings.no_show_grace_minutes - settings.check_in_reminder_minutes)
    to_remind = lock_due(
        BookingStatus.BOOKED,
        Booking.reminder_sent_at.is_(None),
        Booking.check_in_deadline <= now + notice,
    )
    for booking in to_remind:
        booking.reminder_sent_at = now
        session.add(
            Notification(
                user_id=booking.user_id,
                booking_id=booking.id,
                type=NotificationType.CHECK_IN_REMINDER,
                created_at=now,
            )
        )

    buffer = timedelta(minutes=settings.auto_check_out_minutes)
    overdue = lock_due(BookingStatus.CHECKED_IN, func.upper(Booking.period) <= now - buffer)
    for booking in overdue:
        finish(session, booking, booking.period.upper + buffer, settings, auto=True)

    session.commit()
    notices = notify_cancellations(session, source, now, settings) if source else 0
    session.commit()
    return JobReport(len(no_shows), len(to_remind), len(overdue), notices)


#: Set while the simulator runs: it runs the jobs itself, once every simulated minute.
held = threading.Event()


def _tick() -> JobReport:
    if held.is_set():
        return JobReport(0, 0, 0)
    with SessionLocal() as session:
        return run_due_jobs(session, get_clock().now(), get_settings(), get_data_source())


async def job_loop() -> None:
    failing = False
    while True:
        try:
            report = await asyncio.to_thread(_tick)
            if report != JobReport(0, 0, 0):
                logger.info("Background jobs: %s", report)
            failing = False
        except Exception:
            if not failing:  # log an outage once, not every second
                logger.exception("Background jobs failed; retrying")
            failing = True
        await asyncio.sleep(get_settings().job_interval_seconds)
