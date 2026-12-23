from collections.abc import Callable
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.clock import VirtualClock, get_clock
from app.core.config import get_settings
from app.core.db import check_database
from app.datasources import DataSource, get_data_source

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    database: Literal["ok", "unavailable"]
    data_source: str
    data_source_available: bool
    timezone: str
    virtual_time: datetime
    clock_speed: float
    #: Whether /api/dev/* (clock controls, login without password) is available.
    dev_mode: bool
    #: Whether every signed-in user may run the simulator, not only admins.
    demo_mode: bool


def get_db_check() -> Callable[[], bool]:
    return check_database


@router.get("/health", response_model=HealthResponse)
def health(
    clock: Annotated[VirtualClock, Depends(get_clock)],
    data_source: Annotated[DataSource, Depends(get_data_source)],
    db_check: Annotated[Callable[[], bool], Depends(get_db_check)],
) -> HealthResponse:
    db_ok = db_check()
    ds_ok = data_source.is_available()
    return HealthResponse(
        status="ok" if db_ok and ds_ok else "degraded",
        version=get_settings().version,
        database="ok" if db_ok else "unavailable",
        data_source=data_source.name,
        data_source_available=ds_ok,
        timezone=str(clock.tz),
        virtual_time=clock.now(),
        clock_speed=clock.speed,
        dev_mode=get_settings().is_dev,
        demo_mode=get_settings().is_demo,
    )
