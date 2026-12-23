"""The weekly lectures of a driver, the bookings they need, and cancelled lectures.

A lecture on a day needs a booking from ``lecture_booking_before_minutes`` before it until
``lecture_booking_after_minutes`` after it. Lectures of one day whose periods meet are covered by
one booking, as long as it stays within ``booking_max_hours``. Which lectures are cancelled comes
from the university timetable, through the data source.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import exists, func, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.orm import Session

from app.core.clock import TBILISI
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.datasources import DataSource
from app.models import (
    LIVE_STATUSES,
    Booking,
    BookingStatus,
    Lecture,
    Notification,
    NotificationType,
    Spot,
    User,
)

#: More would not fit in a week of lectures.
MAX_LECTURES = 40


# --- the schedule itself ---


def own_lectures(session: Session, user_id: int) -> list[Lecture]:
    return list(
        session.scalars(
            select(Lecture)
            .where(Lecture.user_id == user_id)
            .order_by(Lecture.weekday, Lecture.start_time, Lecture.id)
        )
    )


def get_own_lecture(session: Session, user_id: int, lecture_id: int) -> Lecture:
    lecture = session.scalar(
        select(Lecture).where(Lecture.id == lecture_id, Lecture.user_id == user_id)
    )
    if lecture is None:
        raise AppError(404, ErrorKey.LECTURE_NOT_FOUND)
    return lecture


def check_room(session: Session, user_id: int, adding: int = 1) -> None:
    count = session.scalar(select(func.count()).where(Lecture.user_id == user_id)) or 0
    if count + adding > MAX_LECTURES:
        raise AppError(422, ErrorKey.TOO_MANY_LECTURES, max=MAX_LECTURES)


def load_timetable(session: Session, source: DataSource, user: User) -> list[Lecture]:
    """Replace the driver's schedule with what the university timetable says."""
    lectures = source.get_timetable(user.id)
    for old in own_lectures(session, user.id):
        session.delete(old)
    session.flush()
    new = [
        Lecture(
            user_id=user.id,
            weekday=t.weekday,
            start_time=t.start_time,
            end_time=t.end_time,
            title=t.title,
            cancelled_dates=[],
        )
        for t in lectures[:MAX_LECTURES]
    ]
    session.add_all(new)
    session.commit()
    return own_lectures(session, user.id)


# --- lectures on days ---


@dataclass(frozen=True)
class LectureDay:
    lecture_id: int
    title: str
    day: date
    start: datetime
    end: datetime
    cancelled: bool


@dataclass
class Window:
    """The booking that the lectures of one day need."""

    day: date
    start: datetime
    end: datetime
    lectures: list[LectureDay] = field(default_factory=list)


def lecture_days(
    lectures: list[Lecture], source: DataSource, first: date, days: int
) -> list[LectureDay]:
    """Every lecture on every day of [first, first + days), with its cancellations."""
    last = first + timedelta(days=days - 1)
    cancelled = source.get_cancellations([lec.id for lec in lectures], first, last)
    found = []
    for offset in range(days):
        day = first + timedelta(days=offset)
        for lecture in lectures:
            if lecture.weekday == day.weekday():
                found.append(
                    LectureDay(
                        lecture_id=lecture.id,
                        title=lecture.title,
                        day=day,
                        start=datetime.combine(day, lecture.start_time, TBILISI),
                        end=datetime.combine(day, lecture.end_time, TBILISI),
                        cancelled=day in cancelled.get(lecture.id, set()),
                    )
                )
    return sorted(found, key=lambda d: (d.start, d.end, d.lecture_id))


def windows(days: list[LectureDay], settings: Settings) -> list[Window]:
    """The bookings the lectures that take place need, in order."""
    before = timedelta(minutes=settings.lecture_booking_before_minutes)
    after = timedelta(minutes=settings.lecture_booking_after_minutes)
    longest = timedelta(hours=settings.booking_max_hours)
    found: list[Window] = []
    for lecture in days:
        if lecture.cancelled:
            continue
        start, end = lecture.start - before, lecture.end + after
        last = found[-1] if found else None
        if last and last.day == lecture.day and start <= last.end and end - last.start <= longest:
            last.end = max(last.end, end)
            last.lectures.append(lecture)
        else:
            found.append(Window(lecture.day, start, end, [lecture]))
    return found


def upcoming(
    session: Session, source: DataSource, user: User, now: datetime, settings: Settings
) -> tuple[list[LectureDay], list[Window]]:
    """The lectures of the next days, and the bookings they need that have not ended. A window
    that has begun starts now."""
    today = now.astimezone(TBILISI).date()
    days = lecture_days(own_lectures(session, user.id), source, today, settings.schedule_days_ahead)
    session.commit()  # the source reads with its own connection
    needed = []
    for window in windows(days, settings):
        if window.end - max(window.start, now) < timedelta(minutes=30):
            continue  # over, or nearly
        window.start = max(window.start, now.replace(second=0, microsecond=0))
        needed.append(window)
    return [d for d in days if d.end > now], needed


def covering_booking(
    session: Session, user_id: int, start: datetime, end: datetime
) -> Booking | None:
    """A live booking of the driver that spans all of [start, end). One that only overlaps it
    belongs to another lecture: the windows of a day may overlap by a few minutes."""
    return session.scalar(
        select(Booking)
        .where(
            Booking.user_id == user_id,
            Booking.status.in_(LIVE_STATUSES),
            Booking.period.op("@>")(Range(start, end, bounds="[)")),
        )
        .order_by(func.lower(Booking.period))
        .limit(1)
    )


def lecture_booking(
    session: Session, user_id: int, lecture: LectureDay, now: datetime
) -> Booking | None:
    """The booking for this lecture; for one that has begun, from now on."""
    start = max(lecture.start, now.replace(second=0, microsecond=0))
    return covering_booking(session, user_id, start, lecture.end)


def needs_booking(session: Session, user_id: int, window: Window, now: datetime) -> bool:
    """Whether a lecture of the window has no booking yet."""
    return any(lecture_booking(session, user_id, d, now) is None for d in window.lectures)


# --- cancelled lectures ---


def notify_cancellations(
    session: Session, source: DataSource, now: datetime, settings: Settings
) -> int:
    """A notice for every booking, not yet used, that was made for a lecture that is now
    cancelled: release the spot? Each lecture day is announced once per booking."""
    horizon = now + timedelta(days=settings.schedule_days_ahead)
    bookings = list(
        session.scalars(
            select(Booking)
            .where(
                Booking.status == BookingStatus.BOOKED,
                func.upper(Booking.period) > now,
                func.lower(Booking.period) < horizon,
            )
            # Another process handling the same booking: it sends the notice.
            .with_for_update(skip_locked=True)
        )
    )
    if not bookings:
        return 0
    lectures: dict[int, list[Lecture]] = defaultdict(list)
    for lecture in session.scalars(
        select(Lecture).where(Lecture.user_id.in_({b.user_id for b in bookings}))
    ):
        lectures[lecture.user_id].append(lecture)
    today = now.astimezone(TBILISI).date()
    days = (horizon.astimezone(TBILISI).date() - today).days + 1
    ids = [lec.id for group in lectures.values() for lec in group]
    cancelled = source.get_cancellations(ids, today, today + timedelta(days=days - 1))
    if not cancelled:
        return 0

    sent = 0
    for booking in bookings:
        start, end = booking.period.lower, booking.period.upper
        for lecture in lectures[booking.user_id]:
            for day in sorted(cancelled.get(lecture.id, ())):
                held = (
                    datetime.combine(day, lecture.start_time, TBILISI),
                    datetime.combine(day, lecture.end_time, TBILISI),
                )
                if not (held[0] < end and start < held[1]):
                    continue
                meta = {"lecture_id": lecture.id, "day": day.isoformat(), "title": lecture.title}
                if _already_sent(session, booking.id, meta):
                    continue
                session.add(
                    Notification(
                        user_id=booking.user_id,
                        booking_id=booking.id,
                        type=NotificationType.LECTURE_CANCELLED,
                        created_at=now,
                        meta=meta,
                    )
                )
                sent += 1
    session.flush()
    return sent


def _already_sent(session: Session, booking_id: int, meta: dict) -> bool:
    return bool(
        session.scalar(
            select(
                exists().where(
                    Notification.booking_id == booking_id,
                    Notification.type == NotificationType.LECTURE_CANCELLED,
                    Notification.meta["lecture_id"].as_integer() == meta["lecture_id"],
                    Notification.meta["day"].astext == meta["day"],
                )
            )
        )
    )


def spot_code(session: Session, booking: Booking) -> str:
    return session.get_one(Spot, booking.spot_id).code
