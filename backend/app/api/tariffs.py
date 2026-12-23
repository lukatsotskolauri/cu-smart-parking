"""The price list: everybody may read it, admins may change it."""

from datetime import time
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import error_responses
from app.core.security import AdminUser
from app.models import AuditAction, SpotType
from app.services import audit
from app.services.pricing import FALLBACK_TYPE, Band
from app.services.tariffs import load_bands, replace_bands

router = APIRouter(prefix="/tariffs", tags=["tariffs"])

SessionDep = Annotated[Session, Depends(get_session)]


class BandIn(BaseModel):
    weekdays: list[int] = Field(min_length=1, description="0 = Monday ... 6 = Sunday")
    band: str = Field(min_length=1, max_length=20, pattern=r"^[a-z_]+$")
    start_time: time = Field(description="Local time; whole minutes")
    end_time: time = Field(description="Not after the start: runs past midnight")
    price_per_hour: Decimal = Field(ge=0, le=1000, decimal_places=2)
    free_minutes: int = Field(0, ge=0, le=600)

    @field_validator("weekdays")
    @classmethod
    def _days(cls, days: list[int]) -> list[int]:
        if not all(0 <= d <= 6 for d in days) or len(set(days)) != len(days):
            raise ValueError("weekdays are 0..6, each once")
        return sorted(days)

    @field_validator("start_time", "end_time")
    @classmethod
    def _whole_minutes(cls, moment: time) -> time:
        if moment.second or moment.microsecond or moment.tzinfo:
            raise ValueError("whole minutes of local time")
        return moment


class BandOut(BandIn):
    spot_type: SpotType


class TariffsOut(BaseModel):
    bands: list[BandOut]
    unit_minutes: int = Field(description="Every started unit is charged")
    overtime_surcharge_per_hour: Decimal
    no_show_fee: Decimal
    fallback_type: SpotType = Field(description="Spot types without bands pay this price")


def _out(session: Session, settings: Settings) -> TariffsOut:
    return TariffsOut(
        bands=[
            BandOut(
                spot_type=b.spot_type,
                weekdays=sorted(b.weekdays),
                band=b.band,
                start_time=b.start,
                end_time=b.end,
                price_per_hour=b.price_per_hour,
                free_minutes=b.free_minutes,
            )
            for b in load_bands(session)
        ],
        unit_minutes=settings.billing_unit_minutes,
        overtime_surcharge_per_hour=settings.overtime_surcharge_per_hour,
        no_show_fee=settings.no_show_fee,
        fallback_type=FALLBACK_TYPE,
    )


@router.get("", response_model=TariffsOut)
def tariffs(
    session: SessionDep, settings: Annotated[Settings, Depends(get_settings)]
) -> TariffsOut:
    return _out(session, settings)


@router.put("/{spot_type}", response_model=TariffsOut, responses=error_responses(401, 403, 422))
def replace_tariff(
    spot_type: SpotType,
    bands: list[BandIn],
    admin: AdminUser,
    session: SessionDep,
    settings: Annotated[Settings, Depends(get_settings)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
) -> TariffsOut:
    """Replace all bands of one spot type. They must cover the week exactly once (422
    `errors.tariff_gap` / `errors.tariff_overlap`). An empty list makes the type pay the regular
    price. Bookings that are over keep the cost they had."""
    replace_bands(
        session,
        spot_type,
        [
            Band(
                spot_type=spot_type,
                weekdays=frozenset(b.weekdays),
                band=b.band,
                start=b.start_time,
                end=b.end_time,
                price_per_hour=b.price_per_hour,
                free_minutes=b.free_minutes,
            )
            for b in bands
        ],
    )
    audit.record(
        session,
        AuditAction.TARIFFS,
        clock.now(),
        admin,
        spot_type=spot_type.value,
        bands=len(bands),
    )
    session.commit()
    return _out(session, settings)
