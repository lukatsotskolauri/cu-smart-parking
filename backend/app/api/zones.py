from collections import Counter, defaultdict
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import VirtualClock, get_clock
from app.core.db import get_session
from app.core.errors import AppError, ErrorKey, error_responses
from app.datasources import DataSource, SpotStatus, get_data_source
from app.models import Spot, SpotType, Zone

router = APIRouter(prefix="/zones", tags=["zones"])

ClockDep = Annotated[VirtualClock, Depends(get_clock)]
SessionDep = Annotated[Session, Depends(get_session)]
SourceDep = Annotated[DataSource, Depends(get_data_source)]


class ZoneOut(BaseModel):
    """A section of a lot. free + booked + occupied = total"""

    id: int
    lot_id: int | None
    code: str
    name_ka: str
    name_en: str
    x: float
    y: float
    entrance_distance_m: float
    outline: list[list[float]] = Field(description="Around its aisle and spots, in meters")
    total: int = Field(description="Active spots")
    free: int
    booked: int
    occupied: int = Field(description="Includes cars that are leaving soon")
    leaving_soon: int = Field(description="Part of occupied")


class SpotOut(BaseModel):
    id: int
    code: str
    type: SpotType
    x: float
    y: float
    walk_m: float = Field(description="Walking distance to the main building")
    status: SpotStatus
    leaving_at: datetime | None = Field(description="Only while the status is leaving_soon")


class ZoneSpotsOut(BaseModel):
    zone_id: int
    at: datetime
    spots: list[SpotOut]


@router.get("", response_model=list[ZoneOut])
def list_zones(session: SessionDep, source: SourceDep, clock: ClockDep) -> list[ZoneOut]:
    """Sections of the lots with their current occupancy."""
    counts: dict[str, Counter[SpotStatus]] = defaultdict(Counter)
    for spot in source.get_current_occupancy(clock.now()).spots:
        counts[spot.zone_code][spot.status] += 1
    zones = []
    for zone in session.scalars(select(Zone).order_by(Zone.code)):
        by_status = counts[zone.code]
        leaving = by_status[SpotStatus.LEAVING_SOON]
        zones.append(
            ZoneOut(
                id=zone.id,
                lot_id=zone.lot_id,
                code=zone.code,
                name_ka=zone.name_ka,
                name_en=zone.name_en,
                x=zone.x,
                y=zone.y,
                entrance_distance_m=zone.entrance_distance_m,
                outline=zone.outline,
                total=by_status.total(),
                free=by_status[SpotStatus.FREE],
                booked=by_status[SpotStatus.BOOKED],
                occupied=by_status[SpotStatus.OCCUPIED] + leaving,
                leaving_soon=leaving,
            )
        )
    return zones


@router.get("/{zone_id}/spots", response_model=ZoneSpotsOut, responses=error_responses(404, 422))
def list_spots(
    zone_id: int,
    session: SessionDep,
    source: SourceDep,
    clock: ClockDep,
    at: Annotated[
        AwareDatetime | None, Query(description="With UTC offset; defaults to the virtual now")
    ] = None,
) -> ZoneSpotsOut:
    """Active spots of a zone with their status at a moment."""
    at = (at or clock.now()).astimezone(clock.tz)
    state = {s.spot_id: s for s in source.get_current_occupancy(at).spots}
    if session.get(Zone, zone_id) is None:
        raise AppError(404, ErrorKey.ZONE_NOT_FOUND)
    spots = session.scalars(select(Spot).where(Spot.zone_id == zone_id).order_by(Spot.code))
    return ZoneSpotsOut(
        zone_id=zone_id,
        at=at,
        spots=[
            SpotOut(
                id=s.id,
                code=s.code,
                type=s.type,
                x=s.x,
                y=s.y,
                walk_m=s.walk_m,
                status=state[s.id].status,
                leaving_at=state[s.id].leaving_at,
            )
            for s in spots
            if s.id in state
        ],
    )
