"""Reads booking and price requests typed in Georgian or English.

AI area: NLP
"""

import datetime as dt
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import error_responses
from app.core.explanation import Explanation
from app.core.security import OptionalUser
from app.datasources import DataSource, get_data_source
from app.models import SpotType
from app.services.nlp_booking import interpret
from app.services.pricing import Cost

router = APIRouter(prefix="/nlp", tags=["nlp"])


class ParseRequest(BaseModel):
    text: str = Field(min_length=1, max_length=300, examples=["ხვალ 11-ზე 2 საათით მინდა ადგილი"])


class Fields(BaseModel):
    date: dt.date | None
    start_time: str | None = Field(description='"HH:MM", local time')
    duration_minutes: int | None
    zone_preference: str | None = Field(description="As typed: a section code or letter")
    lot: Literal["west", "central", "north_east"] | None
    spot_type: SpotType | None


class FoundOut(BaseModel):
    field: str
    text: str


class SuggestionOut(BaseModel):
    spot_id: int
    spot_code: str
    zone_code: str
    spot_type: SpotType
    walk_m: float
    prepay: bool = Field(description="A VIP spot for a non-member: pay in advance (simulated)")


class ParseOut(BaseModel):
    text: str
    language: Literal["ka", "en"]
    intent: Literal["book", "price"]
    source: Literal["rules", "llm"] = Field(description="llm: the optional fallback filled gaps")
    confidence: float = Field(ge=0, le=1)
    fields: Fields
    missing: list[Literal["date", "start_time", "duration"]] = Field(
        description="Ask the driver for these, in this order"
    )
    assumed: list[str] = Field(description="date, pm or time: guesses the driver may correct")
    found: list[FoundOut]
    unknown_words: list[str]
    zones: list[str] = Field(description="Section codes the request allows; empty = any")
    unknown_zone: str | None
    start: datetime | None
    end: datetime | None
    price: Decimal | None = Field(description="GEL, if the driver leaves on time")
    cost: Cost | None
    suggestion: SuggestionOut | None
    problem: str | None = Field(description="An error key: why this cannot be booked as it is")
    problem_params: dict
    explanation: Explanation


@router.post("/parse-booking", response_model=ParseOut, responses=error_responses(422))
def parse_booking_request(
    body: ParseRequest,
    user: OptionalUser,
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ParseOut:
    """Understands the request, prices it with the tariffs and suggests the free spot nearest
    to the main building. Books nothing: the driver confirms with ``POST /api/bookings``."""
    result = interpret(session, source, clock, settings, user, body.text)
    parsed, tz = result.parsed, clock.tz
    suggestion = result.suggestion
    return ParseOut(
        text=parsed.text,
        language=parsed.language,
        intent=parsed.intent.value,
        source=result.source,
        confidence=parsed.confidence,
        fields=Fields(
            date=parsed.date,
            start_time=f"{parsed.start_time:%H:%M}" if parsed.start_time else None,
            duration_minutes=parsed.duration_minutes,
            zone_preference=parsed.zone,
            lot=parsed.lot,
            spot_type=parsed.spot_type,
        ),
        missing=parsed.missing,
        assumed=parsed.assumed,
        found=[FoundOut(field=f.field, text=f.text) for f in parsed.found],
        unknown_words=parsed.unknown,
        zones=result.zones,
        unknown_zone=result.unknown_zone,
        start=result.start.astimezone(tz) if result.start else None,
        end=result.end.astimezone(tz) if result.end else None,
        price=result.cost.total if result.cost else None,
        cost=result.cost,
        suggestion=SuggestionOut(
            spot_id=suggestion.spot.id,
            spot_code=suggestion.spot.code,
            zone_code=suggestion.zone_code,
            spot_type=suggestion.spot.type,
            walk_m=suggestion.spot.walk_m,
            prepay=suggestion.prepay,
        )
        if suggestion
        else None,
        problem=result.problem.value if result.problem else None,
        problem_params=result.problem_params,
        explanation=result.explanation,
    )
