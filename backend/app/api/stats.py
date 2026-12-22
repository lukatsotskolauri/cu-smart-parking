"""Statistics for the dashboard."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.services.punctuality import PunctualityStats, punctuality_stats

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/punctuality", response_model=PunctualityStats)
def punctuality(
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
    day: date | None = None,
) -> PunctualityStats:
    """Arrivals of booked drivers on a day (default: today), up to now on the virtual clock:
    the share on time (within the tolerance), the average lateness of late arrivals, and
    no-shows."""
    now = clock.now()
    return punctuality_stats(session, day or now.date(), now, settings)
