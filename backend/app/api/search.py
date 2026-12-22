"""Finds and compares routes to a free spot.

AI area: Search
"""

from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.search import Algorithm, RoadGraph
from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import error_responses
from app.core.explanation import Explanation
from app.core.security import OptionalUser
from app.datasources import DataSource, get_data_source
from app.models import GraphEdge, GraphNode, GraphNodeType
from app.services.rules import bookable_types
from app.services.spot_search import Recommendation, SearchProblem, build_problem, recommend

router = APIRouter(prefix="/search", tags=["search"])
SessionDep = Annotated[Session, Depends(get_session)]


class Preferences(BaseModel):
    zone: str | None = Field(None, description="Zone code; only spots in this zone")
    duration_hours: float = Field(2, gt=0, le=24, description="The spot must stay free this long")


class CompareRequest(BaseModel):
    entrance: str = Field(
        description="Code of the entrance: ENT-1, the gate on Pata Saakadze street"
    )
    preferences: Preferences = Preferences()


class SearchRequest(CompareRequest):
    algorithm: Algorithm = Algorithm.ASTAR


class GraphNodeOut(BaseModel):
    id: int
    code: str
    type: GraphNodeType
    x: float
    y: float


class GraphOut(BaseModel):
    nodes: list[GraphNodeOut]
    edges: list[tuple[int, int]] = Field(description="Pairs of node ids")


class PathPoint(BaseModel):
    node_id: int
    x: float
    y: float


class SearchOut(BaseModel):
    algorithm: Algorithm
    spot_id: int
    spot_code: str
    path: list[PathPoint] = Field(description="From the entrance to the spot")
    cost: float = Field(description="Distance plus the congestion penalty")
    distance_m: float
    nodes_expanded: int
    expansion_order: list[int] = Field(description="Node ids; the last one is the chosen spot")
    time_ms: float
    explanation: Explanation


class CompareOut(BaseModel):
    goals: list[int] = Field(description="Node ids of all spots that match")
    results: list[SearchOut]


@router.get("/graph", response_model=GraphOut)
def road_graph(session: SessionDep) -> GraphOut:
    """The road network, for drawing. It changes only when the parking lot is rebuilt."""
    nodes = session.scalars(select(GraphNode).order_by(GraphNode.id))
    edges = session.execute(
        select(GraphEdge.from_node_id, GraphEdge.to_node_id).order_by(GraphEdge.id)
    )
    return GraphOut(
        nodes=[GraphNodeOut(id=n.id, code=n.code, type=n.type, x=n.x, y=n.y) for n in nodes],
        edges=[(a, b) for a, b in edges],
    )


def get_problem(
    body: CompareRequest,
    user: OptionalUser,
    session: SessionDep,
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
) -> SearchProblem:
    return build_problem(
        session,
        source,
        bookable_types(user),
        body.entrance,
        body.preferences.zone,
        clock.now(),
        timedelta(hours=body.preferences.duration_hours),
    )


def _to_out(graph: RoadGraph, found: Recommendation) -> SearchOut:
    result = found.result
    path = [graph.nodes[n] for n in result.path]
    return SearchOut(
        algorithm=found.algorithm,
        spot_id=result.spot,
        spot_code=path[-1].code,
        path=[PathPoint(node_id=n.id, x=n.x, y=n.y) for n in path],
        cost=result.cost,
        distance_m=result.distance_m,
        nodes_expanded=result.nodes_expanded,
        expansion_order=result.expansion_order,
        time_ms=found.time_ms,
        explanation=found.explanation,
    )


@router.post("/best-spot", response_model=SearchOut, responses=error_responses(401, 404, 422))
def best_spot(
    body: SearchRequest,
    user: OptionalUser,
    session: SessionDep,
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> SearchOut:
    """The spot that the chosen algorithm finds, with the way there."""
    problem = get_problem(body, user, session, source, clock)
    (found,) = recommend(
        problem,
        [body.algorithm],
        settings.search_congestion_weight,
        settings.search_walking_weight,
    )
    return _to_out(problem.graph, found)


@router.post("/compare", response_model=CompareOut, responses=error_responses(401, 404, 422))
def compare(
    problem: Annotated[SearchProblem, Depends(get_problem)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CompareOut:
    """All four algorithms on the same problem."""
    found = recommend(
        problem,
        list(Algorithm),
        settings.search_congestion_weight,
        settings.search_walking_weight,
    )
    return CompareOut(
        goals=sorted(problem.goals), results=[_to_out(problem.graph, f) for f in found]
    )
