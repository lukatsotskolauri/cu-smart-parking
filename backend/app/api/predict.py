"""Predictions about spots: Naive Bayes, the HMM and the chance of a free spot.

AI area: Uncertainty
"""

from dataclasses import asdict
from datetime import date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.probability.free_soon import conditions_at
from app.ai.probability.spot_hmm import STATES, SYMBOLS
from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.explanation import Explanation
from app.core.security import OptionalUser
from app.datasources import DataSource, SpotStatus, get_data_source
from app.models import Spot, SpotType, Zone
from app.services.predictions import (
    MAX_AHEAD,
    Predictor,
    get_predictor,
    hmm_day,
    spot_chance,
    spot_histories,
)
from app.services.rules import bookable_types

router = APIRouter(prefix="/predict", tags=["predict"])

SessionDep = Annotated[Session, Depends(get_session)]
ClockDep = Annotated[VirtualClock, Depends(get_clock)]
PredictorDep = Annotated[Predictor, Depends(get_predictor)]

#: Same values as ``app.ai.probability.history.PHASES``.
LecturePhase = Literal["just_ended", "0-15", "15-30", "30-60", "60+", "none"]
#: Same values as ``app.ai.probability.free_soon.ARRIVALS``.
ArrivalVerdict = Literal["early", "on_time", "late", "no_booking"]


class ConditionsOut(BaseModel):
    weekday: int = Field(description="0 = Monday")
    hour: int
    lecture: LecturePhase = Field(description="Minutes until the next lecture ends")
    leaving_soon: bool
    zone: str
    spot_type: SpotType
    arrival: ArrivalVerdict = Field(description="The parked car against its booked start")


class EvidenceOut(BaseModel):
    """How often a condition was seen when the car left in time (yes) and when not (no)."""

    feature: str
    yes_count: int
    yes_total: int
    p_if_yes: float = Field(description="Smoothed P(condition | left in time)")
    no_count: int
    no_total: int
    p_if_no: float


class ZoneNow(BaseModel):
    cars: int
    leaving_soon: int = Field(description="Cars whose driver has announced it")
    expected_free: float = Field(description="How many of the cars leave within the horizon")
    any_free: float = Field(description="P(at least one of them leaves)")


class FreeSoonOut(BaseModel):
    horizon: int
    conditions: ConditionsOut
    probability: float = Field(description="P(a taken spot becomes free within the horizon)")
    prior: float
    evidence: list[EvidenceOut]
    zone_now: ZoneNow | None = Field(description="Only for the conditions of this moment")
    trained_until: date = Field(description="The first day that the model has not seen")
    explanation: Explanation


@router.get("/free-soon", response_model=FreeSoonOut, responses=error_responses(404, 422))
def free_soon(
    zone: str,
    session: SessionDep,
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: ClockDep,
    predictor: PredictorDep,
    horizon: Annotated[Literal["15", "30"], Query(description="Minutes")] = "15",
    weekday: Annotated[int | None, Query(ge=0, le=6)] = None,
    hour: Annotated[int | None, Query(ge=0, le=23)] = None,
    lecture: LecturePhase | None = None,
    leaving_soon: bool = False,
    spot_type: SpotType = SpotType.REGULAR,
    arrival: ArrivalVerdict = "on_time",
) -> FreeSoonOut:
    """Naive Bayes. Conditions that are left out are those of this moment; the type of the spot
    and the arrival of the car are those of the most common case."""
    if session.scalar(select(Zone.id).where(Zone.code == zone)) is None:
        raise AppError(404, ErrorKey.ZONE_NOT_FOUND)
    session.commit()  # training may take a while
    now, minutes = clock.now(), int(horizon)
    trained_until, models = predictor.models(now)
    current = conditions_at(now, models.timetable, zone, leaving_soon, spot_type.value, arrival)
    chosen = {"weekday": weekday, "hour": hour, "lecture": lecture}
    chosen = {name: value for name, value in chosen.items() if value is not None}
    conditions = asdict(current) | chosen
    model = models.freed.by_horizon[minutes]
    probability = model.probability(conditions)

    zone_now = None
    if not chosen:
        spots = [s for s in source.get_current_occupancy(now).spots if s.zone_code == zone]
        taken = [s for s in spots if s.status in (SpotStatus.OCCUPIED, SpotStatus.LEAVING_SOON)]
        # Every car with the type of its own spot.
        chances = [
            model.probability(
                conditions
                | {"leaving_soon": s.status == SpotStatus.LEAVING_SOON, "spot_type": s.type.value}
            )
            for s in taken
        ]
        stays = 1.0
        for p in chances:
            stays *= 1 - p
        zone_now = ZoneNow(
            cars=len(taken),
            leaving_soon=sum(s.status == SpotStatus.LEAVING_SOON for s in taken),
            expected_free=sum(chances),
            any_free=1 - stays,
        )

    yes, total = model.totals[True], model.totals.total()
    return FreeSoonOut(
        horizon=minutes,
        conditions=ConditionsOut(**conditions),
        probability=probability,
        prior=model.prior(),
        evidence=[
            EvidenceOut.model_validate(e, from_attributes=True) for e in model.evidence(conditions)
        ],
        zone_now=zone_now,
        trained_until=trained_until,
        explanation=Explanation(
            ka=f"ალბათობა, რომ დაკავებული ადგილი {minutes} წუთში გათავისუფლდება, "
            f"{probability:.1%}-ია. ისტორიაში მანქანა დროულად {total} დაკვირვებიდან "
            f"{yes} შემთხვევაში გავიდა.",
            en=f"A taken spot becomes free within {minutes} minutes with a chance of "
            f"{probability:.1%}. In the history, the car left in time in {yes} of {total} "
            f"observations.",
        ),
    )


def _get_spot(session: Session, spot_id: int) -> Spot:
    spot = session.get(Spot, spot_id)
    if spot is None:
        raise AppError(404, ErrorKey.SPOT_NOT_FOUND)
    return spot


class ChanceOut(BaseModel):
    spot_id: int
    at: datetime
    probability: float
    explanation: Explanation


@router.get("/chance", response_model=ChanceOut, responses=error_responses(401, 404, 422))
def chance(
    spot_id: int,
    at: Annotated[AwareDatetime, Query(description="At most 3 hours from now")],
    user: OptionalUser,
    session: SessionDep,
    clock: ClockDep,
    predictor: PredictorDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> ChanceOut:
    """The chance that this spot is free for the driver at that moment."""
    now = clock.now()
    at = at.astimezone(clock.tz)
    if at < now - timedelta(minutes=settings.booking_start_tolerance_minutes):
        raise AppError(422, ErrorKey.START_IN_PAST)
    if at > now + MAX_AHEAD:
        raise AppError(422, ErrorKey.VALIDATION, fields="at")
    spot_type = _get_spot(session, spot_id).type
    user_id, allowed_types = user.id if user else None, bookable_types(user)
    prepaid_types = bookable_types(user, prepaid=True)
    session.commit()  # training may take a while
    _, models = predictor.models(now)
    (history,) = spot_histories(session, now.date(), [spot_id])
    found = spot_chance(
        models,
        history,
        now,
        max(at, now),
        grace=timedelta(minutes=settings.no_show_grace_minutes),
        user_id=user_id,
        spot_type=spot_type,
        allowed_types=allowed_types,
        prepaid_types=prepaid_types,
    )
    return ChanceOut(
        spot_id=spot_id,
        at=found.at,
        probability=found.probability,
        explanation=found.explanation,
    )


class HmmStepOut(BaseModel):
    at: datetime
    observation: str
    belief: list[float] = Field(description="Forward algorithm, in the order of `states`")
    viterbi: str
    actual: str = Field(description="What really happened, as far as it is known now")


class HmmOut(BaseModel):
    spot_code: str
    day: date
    states: list[str]
    symbols: list[str]
    transition: list[list[float]] = Field(description="Rows: from, columns: to")
    emission: list[list[float]] = Field(description="Rows: states, columns: symbols")
    steps: list[HmmStepOut]
    accuracy: float | None = Field(description="Share of steps where Viterbi was right")
    explanation: Explanation


@router.get("/hmm", response_model=HmmOut, responses=error_responses(404, 422))
def hmm(
    spot_id: int,
    session: SessionDep,
    clock: ClockDep,
    predictor: PredictorDep,
    day: Annotated[date | None, Query(description="Defaults to today")] = None,
) -> HmmOut:
    """The hidden states of a spot during a day, in steps of five minutes."""
    now = clock.now()
    day = day or now.date()
    if day > now.date():
        raise AppError(422, ErrorKey.VALIDATION, fields="day")
    code = _get_spot(session, spot_id).code
    session.commit()  # training may take a while
    _, models = predictor.models(now)
    (history,) = spot_histories(session, day, [spot_id])
    found = hmm_day(models, history, day, now)
    return HmmOut(
        spot_code=code,
        day=day,
        states=list(STATES),
        symbols=list(SYMBOLS),
        transition=[list(row) for row in models.hmm.transition],
        emission=[list(row) for row in models.hmm.emission],
        steps=[HmmStepOut.model_validate(s, from_attributes=True) for s in found.steps],
        accuracy=found.accuracy,
        explanation=found.explanation,
    )
