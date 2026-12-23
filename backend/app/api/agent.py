"""The parking assistant: what it perceived and what it recommends."""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.agent import Recommendation
from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import error_responses
from app.core.explanation import Explanation
from app.core.security import CurrentUser
from app.datasources import DataSource, get_data_source
from app.services.agent import advise
from app.services.predictions import Predictor, get_predictor

router = APIRouter(prefix="/agent", tags=["agent"], responses=error_responses(401))


class ContributionOut(BaseModel):
    area: str = Field(description="AI area, as in the UI: search, knowledge, uncertainty, ...")
    method: str = Field(description="astar, minimax_alpha_beta, forward_chaining, ...")
    finding: Explanation


class ActionOut(BaseModel):
    """One tap: call ``method url`` with ``body`` (POST/DELETE), or open the page ``url`` (GET)."""

    method: Literal["POST", "DELETE", "GET"]
    url: str
    body: dict[str, Any] | None = None


class RecommendationOut(BaseModel):
    kind: Literal["release", "check_in", "book", "park_now"]
    utility: float = Field(description="0 to 1: how much it serves the performance measure")
    title: Explanation
    explanation: Explanation
    contributions: list[ContributionOut] = Field(description="Which algorithms decided what")
    price: str = Field(description="Estimated with the tariffs, GEL")
    start: datetime | None
    end: datetime | None
    spot_id: int | None
    spot_code: str | None
    zone_code: str | None
    booking_id: int | None
    action: ActionOut | None


class PerceptsOut(BaseModel):
    now: datetime
    campus_load: float
    lecture_days_without_booking: int
    live_bookings: int
    trust_score: int
    cancelled_lectures: int
    forecast: bool = Field(description="Whether the regression forecast was available")


class AdviceOut(BaseModel):
    percepts: PerceptsOut
    recommendations: list[RecommendationOut]


def to_out(r: Recommendation) -> RecommendationOut:
    return RecommendationOut(
        kind=r.kind.value,
        utility=r.utility,
        title=r.title,
        explanation=r.explanation,
        contributions=[
            ContributionOut(area=c.area, method=c.method, finding=c.finding)
            for c in r.contributions
        ],
        price=f"{r.price:.2f}",
        start=r.start,
        end=r.end,
        spot_id=r.spot_id,
        spot_code=r.spot_code,
        zone_code=r.zone_code,
        booking_id=r.booking_id,
        action=ActionOut(method=r.action.method, url=r.action.url, body=r.action.body)
        if r.action
        else None,
    )


@router.get("/recommendations", response_model=AdviceOut)
def recommendations(
    user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
    predictor: Annotated[Predictor, Depends(get_predictor)],
) -> AdviceOut:
    """One turn of perceive -> decide -> act: up to ``agent_max_recommendations``, best first.
    Nothing is booked here."""
    advice = advise(session, source, clock, settings, predictor, user)
    p = advice.percepts
    return AdviceOut(
        percepts=PerceptsOut(
            now=p.now,
            campus_load=round(p.campus_load, 3),
            lecture_days_without_booking=len(p.needs),
            live_bookings=len(p.bookings),
            trust_score=p.trust_score,
            cancelled_lectures=len(p.notices),
            forecast=bool(p.forecast),
        ),
        recommendations=[to_out(r) for r in advice.recommendations],
    )
