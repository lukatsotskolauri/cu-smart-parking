"""The presentation simulator: start, pause, reset, live metrics, and the AI comparison.

For admins, and in demo mode (``DEMO_MODE``, on in dev mode) for every signed-in user.
Everything it makes is simulated: the panel shows the badge.
"""

from datetime import datetime
from functools import cache
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from app.core.clock import VirtualClock, get_clock
from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.core.errors import AppError, ErrorKey, error_responses
from app.core.explanation import Explanation
from app.core.security import CurrentUser
from app.datasources import get_data_source
from app.models import User, UserRole
from app.simulation.compare import Comparisons
from app.simulation.engine import Policy
from app.simulation.runner import DEFAULT_SPEED, MAX_SPEED, MIN_SPEED, Runner
from app.simulation.scenarios import SCENARIOS

router = APIRouter(prefix="/sim", tags=["simulation"], responses=error_responses(401, 403))


@cache
def get_runner() -> Runner:
    return Runner(SessionLocal, get_data_source(), get_clock(), get_settings())


@cache
def get_comparisons() -> Comparisons:
    return Comparisons(engine, get_data_source(), get_settings())


def get_operator(user: CurrentUser) -> User:
    if user.role != UserRole.ADMIN and not get_settings().is_demo:
        raise AppError(403, ErrorKey.ADMIN_ONLY)
    return user


Operator = Annotated[User, Depends(get_operator)]
RunnerDep = Annotated[Runner, Depends(get_runner)]
ComparisonsDep = Annotated[Comparisons, Depends(get_comparisons)]


class ScenarioOut(BaseModel):
    key: str
    start: str
    end: str
    demand: float
    closed_zones: list[str]
    mass_exit_zone: str | None


class LogEntryOut(BaseModel):
    seq: int
    at: datetime
    #: The AI area that decided; null for what the scenario does or a random choice.
    area: Literal["search", "optimization", "knowledge", "machine_learning"] | None
    kind: str
    text: Explanation


class SimState(BaseModel):
    #: Counts the runs since the server started: the log of a new run starts at seq 1.
    run: int
    status: Literal["idle", "running", "paused", "finished"]
    speed: float
    min_speed: float = MIN_SPEED
    max_speed: float = MAX_SPEED
    scenario: str | None
    policy: Policy | None
    #: See ``Engine.summary``: counts, loads per section, distances, balance, accuracy.
    metrics: dict[str, Any] | None
    log: list[LogEntryOut]
    #: A run is in the database; reset returns to the seed state.
    dirty: bool
    scenarios: list[ScenarioOut]


def _scenarios() -> list[ScenarioOut]:
    return [
        ScenarioOut(
            key=s.key,
            start=s.start.strftime("%H:%M"),
            end=s.end.strftime("%H:%M"),
            demand=s.demand,
            closed_zones=list(s.closed_zones),
            mass_exit_zone=s.mass_exit.zone if s.mass_exit else None,
        )
        for s in SCENARIOS.values()
    ]


def _state(runner: Runner, since: int = 0) -> SimState:
    state = runner.state(since)
    state["log"] = [LogEntryOut(**e.__dict__) for e in state["log"]]
    return SimState(**state, scenarios=_scenarios())


@router.get("", response_model=SimState)
def sim_state(
    _: Operator,
    runner: RunnerDep,
    since: Annotated[int, Query(ge=0, description="Only log entries after this seq")] = 0,
) -> SimState:
    return _state(runner, since)


class StartIn(BaseModel):
    scenario: str
    #: Simulated minutes per real second.
    speed: float = Field(DEFAULT_SPEED, ge=MIN_SPEED, le=MAX_SPEED)
    policy: Policy = Policy.AI


@router.post("/start", response_model=SimState, responses=error_responses(422))
async def start(body: StartIn, _: Operator, runner: RunnerDep) -> SimState:
    """Starts a scenario, or goes on with the paused one (and its new speed). Another
    scenario or policy first resets the run before."""
    runner.start(body.scenario, body.speed, body.policy)
    return _state(runner)


@router.post("/pause", response_model=SimState)
def pause(_: Operator, runner: RunnerDep) -> SimState:
    runner.pause()
    return _state(runner)


@router.post("/reset", response_model=SimState)
def reset(_: Operator, runner: RunnerDep) -> SimState:
    """Back to the state before the first run: its bookings, payments, events, notifications
    and drivers are deleted, trust scores, spots and the clock put back."""
    runner.reset()
    return _state(runner)


class CompareIn(BaseModel):
    scenario: str


class ComparisonOut(BaseModel):
    scenario: str
    status: Literal["running", "done", "failed"]
    progress: float
    #: "ai" and "random": the metrics at the end of the scenario.
    results: dict[str, dict[str, Any]]
    error: str | None


@router.post(
    "/compare", response_model=ComparisonOut, responses=error_responses(409, 422), status_code=202
)
def compare(
    body: CompareIn,
    _: Operator,
    runner: RunnerDep,
    comparisons: ComparisonsDep,
    clock: Annotated[VirtualClock, Depends(get_clock)],
) -> ComparisonOut:
    """Plays the scenario twice, with AI and with random spots, on the same drivers, in a
    transaction that is rolled back. Takes about a minute; poll GET /sim/compare."""
    if body.scenario not in SCENARIOS:
        raise AppError(422, ErrorKey.VALIDATION, fields="scenario")
    if runner.status == "running":
        raise AppError(409, ErrorKey.SIMULATION_RUNNING)
    return ComparisonOut(**comparisons.start(body.scenario, clock.now()).__dict__)


@router.get("/compare", response_model=ComparisonOut | None)
def comparison(_: Operator, comparisons: ComparisonsDep) -> ComparisonOut | None:
    current = comparisons.current
    if current is None:
        return None
    return ComparisonOut(
        scenario=current.scenario,
        status=current.status,  # type: ignore[arg-type]
        progress=current.progress,
        results=current.results,
        error=current.error,
    )
