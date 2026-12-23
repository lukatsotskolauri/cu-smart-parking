"""The price list in the table ``tariffs``: reading it, the defaults, and replacing bands."""

from datetime import time
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.clock import TBILISI
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.models import SpotType, Tariff
from app.services.pricing import FALLBACK_TYPE, Band, Charges, PriceList, TariffError, week_table

WORKDAYS = frozenset(range(5))
WEEKEND = frozenset({5, 6})


def _band(
    kind: SpotType, days: frozenset[int], name: str, hours: tuple[int, int], price: str, free: int
) -> Band:
    return Band(kind, days, name, time(hours[0]), time(hours[1]), Decimal(price), free)


#: What ``make seed`` writes (migration 0006 has a copy). Regular spots: the first 15 minutes are
#: free. VIP spots cost more and have no free minutes.
DEFAULT_BANDS: tuple[Band, ...] = tuple(
    _band(kind, days, name, hours, price, free)
    for kind, free, prices in (
        (SpotType.REGULAR, 15, ("2.00", "1.50", "1.00", "0.50", "1.00")),
        (SpotType.VIP, 0, ("5.00", "4.00", "3.00", "1.50", "3.00")),
    )
    for days, name, hours, price in (
        (WORKDAYS, "peak", (8, 12), prices[0]),
        (WORKDAYS, "day", (12, 17), prices[1]),
        (WORKDAYS, "evening", (17, 22), prices[2]),
        (WORKDAYS, "night", (22, 8), prices[3]),
        (WEEKEND, "day", (8, 22), prices[4]),
        (WEEKEND, "night", (22, 8), prices[3]),
    )
)


def band_row(band: Band) -> dict:
    return {
        "spot_type": band.spot_type,
        "weekdays": sorted(band.weekdays),
        "band": band.band,
        "start_time": band.start,
        "end_time": band.end,
        "price_per_hour": band.price_per_hour,
        "free_minutes": band.free_minutes,
    }


def _from_row(row: Tariff) -> Band:
    return Band(
        spot_type=row.spot_type,
        weekdays=frozenset(row.weekdays),
        band=row.band,
        start=row.start_time,
        end=row.end_time,
        price_per_hour=row.price_per_hour,
        free_minutes=row.free_minutes,
    )


def load_bands(session: Session) -> list[Band]:
    rows = session.scalars(select(Tariff).order_by(Tariff.spot_type, Tariff.id))
    return [_from_row(row) for row in rows]


def load_prices(session: Session) -> PriceList:
    return PriceList(load_bands(session), TBILISI)


def charges_of(settings: Settings) -> Charges:
    return Charges(
        unit_minutes=settings.billing_unit_minutes,
        overtime_surcharge_per_hour=settings.overtime_surcharge_per_hour,
        no_show_fee=settings.no_show_fee,
    )


def replace_bands(session: Session, spot_type: SpotType, bands: list[Band]) -> None:
    """All bands of one spot type at once, so the week is never half covered.

    No bands: the type pays the regular price again (not possible for regular spots).
    """
    if bands or spot_type == FALLBACK_TYPE:
        try:
            week_table(bands)
        except TariffError as exc:
            key = ErrorKey.TARIFF_GAP if exc.problem == "gap" else ErrorKey.TARIFF_OVERLAP
            raise AppError(422, key, weekday=exc.weekday, time=f"{exc.at:%H:%M}") from exc
    session.execute(delete(Tariff).where(Tariff.spot_type == spot_type))
    session.add_all(Tariff(**band_row(band)) for band in bands)
    session.commit()
