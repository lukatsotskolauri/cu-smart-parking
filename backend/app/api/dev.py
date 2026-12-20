"""Developer-only endpoints. Mounted only when APP_ENV=dev (see app.main)."""

from datetime import datetime
from typing import Annotated, Self

from fastapi import APIRouter, Depends
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from app.core.clock import VirtualClock, get_clock

router = APIRouter(prefix="/dev", tags=["dev"])

MINUTES_PER_YEAR = 366 * 24 * 60


class ClockState(BaseModel):
    now: datetime
    speed: float
    timezone: str


class ClockUpdate(BaseModel):
    """Fields are applied in this order: reset, set, advance_minutes, speed."""

    model_config = ConfigDict(extra="forbid")

    reset: bool = Field(False, description="Return to the demo start at speed 1")
    set: AwareDatetime | None = Field(None, description="Jump to this moment (with UTC offset)")
    advance_minutes: float | None = Field(None, ge=-MINUTES_PER_YEAR, le=MINUTES_PER_YEAR)
    speed: float | None = Field(None, ge=0, le=86_400, description="0 freezes the clock")

    @model_validator(mode="after")
    def _not_empty(self) -> Self:
        if not self.reset and self.set is self.advance_minutes is self.speed is None:
            raise ValueError("provide at least one of: reset, set, advance_minutes, speed")
        return self


def _state(clock: VirtualClock) -> ClockState:
    return ClockState(now=clock.now(), speed=clock.speed, timezone=str(clock.tz))


@router.get("/clock", response_model=ClockState)
def read_clock(clock: Annotated[VirtualClock, Depends(get_clock)]) -> ClockState:
    return _state(clock)


@router.post("/clock", response_model=ClockState)
def update_clock(
    update: ClockUpdate, clock: Annotated[VirtualClock, Depends(get_clock)]
) -> ClockState:
    if update.reset:
        clock.reset()
    if update.set is not None:
        clock.set(update.set)
    if update.advance_minutes is not None:
        clock.advance(update.advance_minutes)
    if update.speed is not None:
        clock.set_speed(update.speed)
    return _state(clock)
