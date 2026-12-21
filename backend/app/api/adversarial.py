"""Recommends a zone with Minimax and Alpha-Beta.

AI area: Search
"""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.ai.adversarial import GameNode
from app.core.clock import VirtualClock, get_clock
from app.core.db import get_session
from app.core.errors import error_responses
from app.core.explanation import Explanation
from app.core.security import OptionalUser
from app.datasources import DataSource, get_data_source
from app.models import UserRole
from app.services.zone_choice import (
    TURN_MINUTES,
    Search,
    recent_arrivals,
    recommend_zone,
    zone_options,
)

router = APIRouter(prefix="/adversarial", tags=["adversarial"])


class ZoneRequest(BaseModel):
    preferred_zone: str | None = Field(None, description="Zone code; without it, near an entrance")
    duration_hours: float = Field(2, gt=0, le=24, description="The spot must stay free this long")
    depth: int = Field(3, ge=1, le=4, description="Turns to look ahead, both sides together")
    rivals_per_turn: int | None = Field(
        None, ge=1, le=100, description="Default: what was observed in the last half hour"
    )


class ZoneRiskOut(BaseModel):
    zone: str
    free: int
    value: float = Field(description="Chance of a spot x convenience, in the worst case")
    risk: float = Field(description="Chance of ending up without a spot, in the worst case")


class SearchStats(BaseModel):
    nodes: int
    time_ms: float


class TreeNode(BaseModel):
    move: str = Field(description="Zone code; empty at the root")
    is_max: bool = Field(description="Our driver moves next")
    value: float
    pruned: bool = Field(description="Alpha-Beta never looked at this node")
    children: list["TreeNode"]


class ZoneAdviceOut(BaseModel):
    recommended_zone: str
    risk: float
    zones: list[ZoneRiskOut] = Field(description="Best first")
    rivals_per_turn: int
    turn_minutes: int
    minimax: SearchStats
    alpha_beta: SearchStats
    tree: TreeNode
    explanation: Explanation


def _tree(full: GameNode, seen: GameNode | None) -> TreeNode:
    """The complete tree, marking what Alpha-Beta skipped."""
    pruned = seen is None or seen.value is None
    seen_children = [None] * len(full.children) if pruned else seen.children
    return TreeNode(
        move=full.move,
        is_max=full.is_max,
        value=full.value,
        pruned=pruned,
        children=[_tree(f, s) for f, s in zip(full.children, seen_children, strict=True)],
    )


def _stats(search: Search) -> SearchStats:
    return SearchStats(nodes=search.nodes, time_ms=search.time_ms)


@router.post(
    "/recommend-zone", response_model=ZoneAdviceOut, responses=error_responses(401, 404, 422)
)
def recommend(
    body: ZoneRequest,
    user: OptionalUser,
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
) -> ZoneAdviceOut:
    """The safest zone if the other drivers always take the spots that hurt us most.

    A simplified worst-case model, not a true two-player game. Without a login it assumes a
    student.
    """
    now = clock.now()
    options = zone_options(
        session,
        source,
        user.role if user else UserRole.STUDENT,
        body.preferred_zone,
        now,
        timedelta(hours=body.duration_hours),
    )
    advice = recommend_zone(
        options, body.rivals_per_turn or recent_arrivals(source, now), body.depth
    )
    best = advice.zones[0]
    return ZoneAdviceOut(
        recommended_zone=best.code,
        risk=best.risk,
        zones=[
            ZoneRiskOut(zone=z.code, free=z.free, value=z.value, risk=z.risk) for z in advice.zones
        ],
        rivals_per_turn=advice.rivals_per_turn,
        turn_minutes=TURN_MINUTES,
        minimax=_stats(advice.minimax),
        alpha_beta=_stats(advice.alpha_beta),
        tree=_tree(advice.minimax.tree, advice.alpha_beta.tree),
        explanation=advice.explanation,
    )
