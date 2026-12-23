"""The campus map: lots with their load, sections, roads, buildings and the entrance."""

from collections import Counter, defaultdict
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import VirtualClock, get_clock
from app.core.db import get_session
from app.datasources import DataSource, SpotStatus, get_data_source
from app.models import CampusFeature, CampusFeatureKind, Lot, Zone

router = APIRouter(prefix="/campus", tags=["campus"])

Points = list[list[float]]


class LotOut(BaseModel):
    """free + booked + occupied = total"""

    id: int
    code: str
    name_ka: str
    name_en: str
    outline: Points = Field(description="Polygon in campus meters")
    entrance_distance_m: float
    zone_ids: list[int] = Field(description="Its sections, as in /api/zones")
    total: int
    free: int
    booked: int
    occupied: int = Field(description="Includes cars that are leaving soon")
    leaving_soon: int


class FeatureOut(BaseModel):
    kind: CampusFeatureKind
    code: str
    name_ka: str
    name_en: str
    points: Points
    width_m: float | None


class CampusOut(BaseModel):
    lots: list[LotOut]
    features: list[FeatureOut]
    #: [min_x, min_y, max_x, max_y] of the campus (lots, campus roads, buildings, the gate), in
    #: meters. Public streets go on beyond it.
    bounds: list[float]


@router.get("", response_model=CampusOut)
def campus(
    session: Annotated[Session, Depends(get_session)],
    source: Annotated[DataSource, Depends(get_data_source)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
) -> CampusOut:
    """Everything the overview map needs, with the current load of every lot."""
    zones = session.scalars(select(Zone)).all()
    lot_of_zone = {z.code: z.lot_id for z in zones}
    zone_ids: dict[int, list[int]] = defaultdict(list)
    for zone in sorted(zones, key=lambda z: z.code):
        zone_ids[zone.lot_id].append(zone.id)
    counts: dict[int, Counter[SpotStatus]] = defaultdict(Counter)
    for spot in source.get_current_occupancy(clock.now()).spots:
        counts[lot_of_zone.get(spot.zone_code)][spot.status] += 1

    lots = []
    for lot in session.scalars(select(Lot).order_by(Lot.id)):
        by_status = counts[lot.id]
        leaving = by_status[SpotStatus.LEAVING_SOON]
        lots.append(
            LotOut(
                id=lot.id,
                code=lot.code,
                name_ka=lot.name_ka,
                name_en=lot.name_en,
                outline=lot.outline,
                entrance_distance_m=lot.entrance_distance_m,
                zone_ids=zone_ids[lot.id],
                total=by_status.total(),
                free=by_status[SpotStatus.FREE],
                booked=by_status[SpotStatus.BOOKED],
                occupied=by_status[SpotStatus.OCCUPIED] + leaving,
                leaving_soon=leaving,
            )
        )
    features = [
        FeatureOut(
            kind=f.kind,
            code=f.code,
            name_ka=f.name_ka,
            name_en=f.name_en,
            points=f.points,
            width_m=f.width_m,
        )
        for f in session.scalars(select(CampusFeature).order_by(CampusFeature.id))
    ]
    points = [p for lot in lots for p in lot.outline] + [
        p for f in features if f.kind != CampusFeatureKind.STREET for p in f.points
    ]
    xs, ys = [p[0] for p in points] or [0], [p[1] for p in points] or [0]
    return CampusOut(lots=lots, features=features, bounds=[min(xs), min(ys), max(xs), max(ys)])
