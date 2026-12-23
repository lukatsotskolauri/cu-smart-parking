"""Asks the knowledge base, and shows what it knows. Changes nothing.

AI area: Knowledge
"""

from dataclasses import replace
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.knowledge import (
    Decision,
    Proof,
    ProofStep,
    Statement,
    TrustFacts,
    ask_can_book,
    knowledge_base,
    new_trust_score,
    points,
    prove_trust_change,
)
from app.ai.knowledge.base import Topic
from app.ai.knowledge.language import show
from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.explanation import Explanation
from app.core.security import CurrentUser
from app.datasources import DataSource, get_data_source
from app.models import EventType, Spot, SpotType, User, UserRole
from app.services.alternatives import open_spots
from app.services.rules import booking_facts, rule_text

router = APIRouter(prefix="/knowledge", tags=["knowledge"])

ClockDep = Annotated[VirtualClock, Depends(get_clock)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class CanBookRequest(BaseModel):
    """Can this user book this spot at this time?"""

    user_id: int | None = Field(None, description="Another user: only for admins and demos")
    spot_id: int
    start: AwareDatetime
    end: AwareDatetime
    spot_type: SpotType | None = Field(None, description="What if the spot had this type?")
    is_vip_member: bool | None = Field(None, description="What if the user was (not) a member?")
    prepaid: bool = Field(False, description="The booking would be paid in advance")


class ModelCheckOut(BaseModel):
    answer: bool | None = Field(description="Whether CanBook follows; null if it is open")
    agrees: bool = Field(description="Forward chaining came to the same answer")
    propositions: int
    visited: int = Field(description="Partial and complete assignments that were tried")
    models: int = Field(description="Worlds in which everything known is true")


class CanBookOut(BaseModel):
    decision: Decision
    facts: list[Statement] = Field(description="Everything that is known, needed or not")
    fired: list[ProofStep] = Field(description="All rules that fired, in that order")
    model_check: ModelCheckOut
    spot_is_free: bool = Field(
        description="Not a question for the rules, but a booking needs this as well"
    )


@router.post("/can-book", response_model=CanBookOut, responses=error_responses(401, 404, 422))
def can_book(
    body: CanBookRequest,
    user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: ClockDep,
    settings: SettingsDep,
) -> CanBookOut:
    if body.end <= body.start:
        raise AppError(422, ErrorKey.END_BEFORE_START)
    if body.user_id not in (None, user.id):
        # In dev mode anybody can log in as anybody, so there is nothing to protect.
        may_ask = settings.is_dev or user.role == UserRole.ADMIN
        user = session.get(User, body.user_id) if may_ask else None
        if user is None:
            raise AppError(404, ErrorKey.USER_NOT_FOUND)
    spot = session.get(Spot, body.spot_id)
    if spot is None or not spot.is_active:
        raise AppError(404, ErrorKey.SPOT_NOT_FOUND)

    spot_type = body.spot_type or spot.type
    facts = booking_facts(
        session, user, spot_type, body.start, body.end, clock.now(), settings, body.prepaid
    )
    if body.is_vip_member is not None:
        facts = replace(facts, is_vip_member=body.is_vip_member)
    open_now = open_spots(session, source, [spot.type], body.start, body.end)
    decision, inference, check = ask_can_book(facts)
    return CanBookOut(
        decision=decision,
        facts=inference.facts(),
        fired=inference.steps(),
        model_check=ModelCheckOut(
            answer=check.answer,
            agrees=check.answer is decision.allowed,
            propositions=check.propositions,
            visited=check.visited,
            models=check.models,
        ),
        spot_is_free=any(s.id == body.spot_id for s in open_now),
    )


class TrustOut(BaseModel):
    before: int
    after: int
    proofs: list[Proof] = Field(description="Empty if no rule is about this behaviour")


@router.get("/trust", response_model=TrustOut, responses=error_responses(401, 422))
def trust(
    event: Literal[EventType.NO_SHOW, EventType.CANCEL, EventType.ENTER],
    minutes: Annotated[int, Query(ge=-1440, le=1440, description="After the planned start")],
    user: CurrentUser,
    clock: ClockDep,
    settings: SettingsDep,
) -> TrustOut:
    """What this behaviour would do to the trust score of the current user."""
    start = clock.now()
    facts = TrustFacts(
        event=event,
        at=start + timedelta(minutes=minutes),
        start=start,
        created_at=start - timedelta(days=1),
        grace_minutes=settings.no_show_grace_minutes,
    )
    return TrustOut(
        before=user.trust_score,
        after=new_trust_score(user.trust_score, facts),
        proofs=prove_trust_change(facts),
    )


class KnownRule(BaseModel):
    id: str
    topic: Topic
    formula: str = Field(examples=["VIP(spot) ∧ ¬VIPMember(user) → ¬CanBook(user, spot)"])
    text: Explanation
    points: int | None = Field(description="Change of the trust score")


class RulesOut(BaseModel):
    rules: list[KnownRule]
    parameters: dict[str, str] = Field(description="Values of the names in the formulas")


@router.get("/rules", response_model=RulesOut)
def rules(settings: SettingsDep) -> RulesOut:
    """The rules as they stand in the rules file."""
    kb = knowledge_base()
    return RulesOut(
        rules=[
            KnownRule(
                id=rule.id,
                topic=rule.topic,
                formula=rule.formula,
                text=rule_text(rule, settings),
                points=points(rule.conclusion.atom) if rule.topic == "trust" else None,
            )
            for rule in kb.rules.values()
        ],
        parameters={
            **{name: show(p.term) for name, p in kb.parameters.items()},
            "max_per_day": str(settings.booking_max_per_day),
            "grace_minutes": f"{settings.no_show_grace_minutes}min",
        },
    )
