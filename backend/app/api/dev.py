"""Developer-only endpoints. Mounted only when APP_ENV=dev (see app.main)."""

from datetime import date, datetime, timedelta
from typing import Annotated, Self

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from app.core.clock import TBILISI, VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.datasources import DataSource, get_data_source
from app.models import Lecture
from app.services.schedule import notify_cancellations

router = APIRouter(prefix="/dev", tags=["dev"])

MINUTES_PER_YEAR = 366 * 24 * 60


class ClockState(BaseModel):
    now: datetime
    speed: float
    timezone: str


class ClockUpdate(BaseModel):
    """Fields are applied in this order: reset, set, advance_minutes, speed."""

    model_config = ConfigDict(extra="forbid")

    reset: bool = Field(False, description="Return to the demo start at speed 1")
    set: AwareDatetime | None = Field(None, description="Jump to this moment (with UTC offset)")
    advance_minutes: float | None = Field(None, ge=-MINUTES_PER_YEAR, le=MINUTES_PER_YEAR)
    speed: float | None = Field(None, ge=0, le=86_400, description="0 freezes the clock")

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if not self.reset and self.set is self.advance_minutes is self.speed is None:
            raise ValueError("provide at least one of: reset, set, advance_minutes, speed")
        return self


def _state(clock: VirtualClock) -> ClockState:
    return ClockState(now=clock.now(), speed=clock.speed, timezone=str(clock.tz))


@router.get("/clock", response_model=ClockState)
def read_clock(clock: Annotated[VirtualClock, Depends(get_clock)]) -> ClockState:
    return _state(clock)


@router.post("/clock", response_model=ClockState)
def update_clock(
    update: ClockUpdate, clock: Annotated[VirtualClock, Depends(get_clock)]
) -> ClockState:
    if update.reset:
        clock.reset()
    if update.set is not None:
        clock.set(update.set)
    if update.advance_minutes is not None:
        clock.advance(update.advance_minutes)
    if update.speed is not None:
        clock.set_speed(update.speed)
    return _state(clock)


class LectureCancel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    day: date | None = Field(None, description="Default: the next day of this lecture")
    cancelled: bool = Field(True, description="False takes the cancellation back")


class LectureCancelled(BaseModel):
    lecture_id: int
    day: date
    cancelled: bool
    #: New "release the spot?" notifications.
    notified: int


@router.post(
    "/lectures/{lecture_id}/cancel",
    response_model=LectureCancelled,
    responses=error_responses(404, 422),
)
def cancel_lecture(
    lecture_id: int,
    body: LectureCancel,
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> LectureCancelled:
    """The university timetable cancels a lecture on one day (simulated). Drivers with a
    booking for it are notified at once."""
    lecture = session.get(Lecture, lecture_id)
    if lecture is None:
        raise AppError(404, ErrorKey.LECTURE_NOT_FOUND)
    today = clock.now().astimezone(TBILISI).date()
    day = body.day or today + timedelta(days=(lecture.weekday - today.weekday()) % 7)
    if day.weekday() != lecture.weekday:
        raise AppError(422, ErrorKey.VALIDATION, fields="day")
    session.commit()  # the source writes with its own connection
    if not source.set_cancelled(lecture_id, day, body.cancelled):
        raise AppError(404, ErrorKey.LECTURE_NOT_FOUND)
    notified = notify_cancellations(session, source, clock.now(), settings)
    session.commit()
    return LectureCancelled(
        lecture_id=lecture_id, day=day, cancelled=body.cancelled, notified=notified
    )
