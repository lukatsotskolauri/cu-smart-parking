"""Tries the booking rules without booking.

AI area: Knowledge
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.logic import FREE_CANCEL_MINUTES, TRUST_RULES, Decision, decide_booking
from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.explanation import Explanation
from app.core.security import CurrentUser
from app.models import SpotType
from app.services.rules import booking_facts

router = APIRouter(prefix="/rules", tags=["rules"])


class EvaluateRequest(BaseModel):
    spot_type: SpotType = SpotType.REGULAR
    start: AwareDatetime
    end: AwareDatetime


class TrustRuleOut(BaseModel):
    id: str
    points: int = Field(description="Change of the trust score")
    text: Explanation


class EvaluateOut(BaseModel):
    trust_score: int
    decision: Decision
    trust_rules: list[TrustRuleOut]


@router.post("/evaluate", response_model=EvaluateOut, responses=error_responses(401, 422))
def evaluate_rules(
    body: EvaluateRequest,
    user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> EvaluateOut:
    """What the rules would say if the current user sent this booking now. Books nothing."""
    if body.end <= body.start:
        raise AppError(422, ErrorKey.END_BEFORE_START)
    facts = booking_facts(
        session, user, body.spot_type, body.start, body.end, clock.now(), settings
    )
    numbers = {
        "free_cancel_minutes": FREE_CANCEL_MINUTES,
        "grace_minutes": settings.no_show_grace_minutes,
    }
    return EvaluateOut(
        trust_score=user.trust_score,
        decision=decide_booking(facts)[0],
        trust_rules=[
            TrustRuleOut(
                id=rule.id,
                points=rule.then,
                text=Explanation(
                    ka=rule.because.ka.format(**numbers), en=rule.because.en.format(**numbers)
                ),
            )
            for rule in TRUST_RULES
        ],
    )
