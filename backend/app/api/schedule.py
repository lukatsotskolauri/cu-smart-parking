"""The driver's weekly lectures, the coming lecture days and the bookings suggested for them."""

from datetime import date, datetime, time
from typing import Annotated, Self

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.orm import Session

from app.ai.agent import Need
from app.api.agent import RecommendationOut, to_out
from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import error_responses
from app.core.security import CurrentUser
from app.datasources import DataSource, get_data_source
from app.models import Lecture
from app.services import schedule
from app.services.agent import plan_needs
from app.services.predictions import Predictor, get_predictor

router = APIRouter(prefix="/schedule", tags=["schedule"], responses=error_responses(401))

SessionDep = Annotated[Session, Depends(get_session)]
SourceDep = Annotated[DataSource, Depends(get_data_source)]
ClockDep = Annotated[VirtualClock, Depends(get_clock)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class LectureIn(BaseModel):
    weekday: int = Field(ge=0, le=6, description="0 = Monday")
    start_time: time
    end_time: time
    title: str = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def _times(self) -> Self:
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class LectureOut(BaseModel):
    id: int
    weekday: int
    start_time: time
    end_time: time
    title: str


class BookingRef(BaseModel):
    id: int
    spot_code: str
    status: str


class LectureDayOut(BaseModel):
    lecture_id: int
    title: str
    day: date
    start: datetime
    end: datetime
    cancelled: bool
    #: A live booking of the driver for this lecture.
    booking: BookingRef | None


class UpcomingOut(BaseModel):
    days: list[LectureDayOut]
    #: One for every lecture day (or block of lectures) that no booking covers yet.
    suggestions: list[RecommendationOut]


def _out(lecture: Lecture) -> LectureOut:
    return LectureOut(
        id=lecture.id,
        weekday=lecture.weekday,
        start_time=lecture.start_time,
        end_time=lecture.end_time,
        title=lecture.title,
    )


@router.get("/lectures", response_model=list[LectureOut])
def my_lectures(user: CurrentUser, session: SessionDep) -> list[LectureOut]:
    return [_out(lecture) for lecture in schedule.own_lectures(session, user.id)]


@router.post(
    "/lectures", response_model=LectureOut, status_code=201, responses=error_responses(422)
)
def add_lecture(body: LectureIn, user: CurrentUser, session: SessionDep) -> LectureOut:
    schedule.check_room(session, user.id)
    lecture = Lecture(user_id=user.id, cancelled_dates=[], **body.model_dump())
    session.add(lecture)
    session.commit()
    return _out(lecture)


@router.put("/lectures/{lecture_id}", response_model=LectureOut, responses=error_responses(404))
def change_lecture(
    lecture_id: int, body: LectureIn, user: CurrentUser, session: SessionDep
) -> LectureOut:
    lecture = schedule.get_own_lecture(session, user.id, lecture_id)
    for name, value in body.model_dump().items():
        setattr(lecture, name, value)
    session.commit()
    return _out(lecture)


@router.delete("/lectures/{lecture_id}", status_code=204, responses=error_responses(404))
def delete_lecture(lecture_id: int, user: CurrentUser, session: SessionDep) -> Response:
    session.delete(schedule.get_own_lecture(session, user.id, lecture_id))
    session.commit()
    return Response(status_code=204)


@router.post("/load-timetable", response_model=list[LectureOut])
def load_timetable(user: CurrentUser, session: SessionDep, source: SourceDep) -> list[LectureOut]:
    """Replace the schedule with the university timetable (in the mock phase: the one the seed
    generated for this driver)."""
    return [_out(lecture) for lecture in schedule.load_timetable(session, source, user)]


@router.get("/upcoming", response_model=UpcomingOut)
def upcoming(
    user: CurrentUser,
    session: SessionDep,
    source: SourceDep,
    clock: ClockDep,
    settings: SettingsDep,
    predictor: Annotated[Predictor, Depends(get_predictor)],
) -> UpcomingOut:
    """The lectures of the next days, and a booking for every one that has none: from
    ``lecture_booking_before_minutes`` before it to ``lecture_booking_after_minutes`` after it."""
    now = clock.now()
    days, windows = schedule.upcoming(session, source, user, now, settings)
    days_out = []
    for d in days:
        booking = schedule.lecture_booking(session, user.id, d, now)
        days_out.append(
            LectureDayOut(
                lecture_id=d.lecture_id,
                title=d.title,
                day=d.day,
                start=d.start,
                end=d.end,
                cancelled=d.cancelled,
                booking=BookingRef(
                    id=booking.id,
                    spot_code=schedule.spot_code(session, booking),
                    status=booking.status.value,
                )
                if booking
                else None,
            )
        )
    needs = [
        Need(w.day, w.start, w.end, tuple(lec.title for lec in w.lectures))
        for w in windows
        if schedule.needs_booking(session, user.id, w, now)
    ]
    plans = plan_needs(session, source, clock, settings, predictor, user, needs)
    return UpcomingOut(days=days_out, suggestions=[to_out(r) for r in plans])
