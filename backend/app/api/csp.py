"""Plans spots for a batch of requests.

AI area: Optimization
"""

from datetime import datetime, timedelta
from typing import Annotated, Self

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.csp import Request
from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.explanation import Explanation
from app.datasources import DataSource, get_data_source
from app.models import SpotType, UserRole, Zone
from app.services.assignment import assign, explain_plan, explain_request, sample_requests
from app.services.rules import is_peak

router = APIRouter(prefix="/csp", tags=["csp"])
SessionDep = Annotated[Session, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
MAX_REQUESTS = 60


class RequestModel(BaseModel):
    """A pending request. It names no user, so a plan reveals nothing about anybody."""

    id: str = Field(min_length=1, max_length=40)
    role: UserRole = UserRole.STUDENT
    trust_score: int = Field(100, ge=0, le=150)
    start: AwareDatetime
    end: AwareDatetime
    preferred_zone: str | None = Field(None, description="Zone code; a wish, not a condition")


class AssignRequest(BaseModel):
    requests: list[RequestModel] = Field(min_length=1, max_length=MAX_REQUESTS)

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        if len({r.id for r in self.requests}) < len(self.requests):
            raise ValueError("request ids must be unique")
        return self


class AssignmentOut(BaseModel):
    request_id: str
    spot_id: int | None = Field(description="None: on the waiting list")
    spot_code: str | None
    spot_type: SpotType | None
    zone: str | None
    explanation: Explanation


class ZoneLoadOut(BaseModel):
    """Share of spots that are not free all the time, in the busiest of the requested periods."""

    zone: str
    before: float
    after: float


class AssignOut(BaseModel):
    assignments: list[AssignmentOut]
    zones: list[ZoneLoadOut]
    lots: list[ZoneLoadOut] = Field(description="The same by lot; `zone` holds the lot code")
    load_limit: float
    contested_zones: list[str] = Field(description="Higher trust scores chose first here")
    nodes: int = Field(description="Values the solver tried")
    backtracks: int
    is_proven: bool = Field(description="False if the solver hit its limit and may have missed one")
    explanation: Explanation


@router.get("/sample-requests", response_model=list[RequestModel])
def samples(
    session: SessionDep,
    clock: Annotated[VirtualClock, Depends(get_clock)],
    settings: SettingsDep,
    count: Annotated[int, Query(ge=1, le=MAX_REQUESTS)] = 20,
    hours_ahead: Annotated[float, Query(ge=0, le=24)] = 0,
) -> list[RequestModel]:
    """Invented requests for trying out the assignment."""
    # Nearest to the entrance first: those are the most popular ones.
    zones = session.scalars(select(Zone.code).order_by(Zone.entrance_distance_m, Zone.code)).all()
    now: datetime = clock.now() + timedelta(hours=hours_ahead)
    return [
        RequestModel.model_validate(r, from_attributes=True)
        for r in sample_requests(zones, count, now, settings)
    ]


@router.post("/assign", response_model=AssignOut, responses=error_responses(404, 422))
def assign_batch(
    body: AssignRequest,
    session: SessionDep,
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
    settings: SettingsDep,
) -> AssignOut:
    """Plan spots for all requests at once. Books nothing."""
    requests = []
    for r in body.requests:
        if r.end <= r.start:
            raise AppError(422, ErrorKey.END_BEFORE_START)
        start, end = r.start.astimezone(clock.tz), r.end.astimezone(clock.tz)
        requests.append(
            Request(
                id=r.id,
                role=r.role,
                trust_score=r.trust_score,
                start=start,
                end=end,
                preferred_zone=r.preferred_zone,
                in_peak=is_peak(start, end, settings),
            )
        )
    plan = assign(session, source, requests, settings)

    def to_out(request: Request) -> AssignmentOut:
        spot = plan.spots.get(request.id)
        return AssignmentOut(
            request_id=request.id,
            spot_id=spot and spot.id,
            spot_code=spot and spot.code,
            spot_type=spot and spot.type,
            zone=spot and spot.zone,
            explanation=explain_request(request, plan),
        )

    return AssignOut(
        assignments=[to_out(r) for r in requests],
        zones=[
            ZoneLoadOut(zone=z, before=before, after=plan.load_after[z])
            for z, before in plan.load_before.items()
        ],
        lots=[
            ZoneLoadOut(zone=lot, before=before, after=(plan.lot_load_after or {})[lot])
            for lot, before in (plan.lot_load_before or {}).items()
        ],
        load_limit=settings.zone_load_limit,
        contested_zones=list(plan.contested_zones),
        nodes=plan.stats.nodes,
        backtracks=plan.stats.backtracks,
        is_proven=plan.stats.gave_up == 0,
        explanation=explain_plan(requests, plan, settings.zone_load_limit),
    )
