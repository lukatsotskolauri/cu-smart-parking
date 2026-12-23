"""What a stay costs, from the tariff bands. Pure: no database and no clock.

A stay is cut into billing units of ``unit_minutes`` (15 by default) that begin after the free
minutes. Every started unit costs its share of the hourly price of the band in which it begins,
so a stay from 11:30 to 13:00 pays the peak price for two units and the day price for four.
Units that begin at or after the booked end are overtime: they cost the band price plus the
overtime surcharge.

Band times are local time (Asia/Tbilisi). A band whose end is not after its start runs past
midnight, e.g. 22:00-08:00, and belongs to the weekday on which it starts; 00:00-00:00 is the
whole day. The bands of a spot type must cover every minute of the week exactly once.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import datetime, time, timedelta, tzinfo
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel

from app.models import SpotType

CENT = Decimal("0.01")
DAY_MINUTES = 24 * 60
WEEK_MINUTES = 7 * DAY_MINUTES
#: Spot types without bands of their own pay the regular price.
FALLBACK_TYPE = SpotType.REGULAR


def money(amount: Decimal) -> Decimal:
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def _minute_of_day(moment: time) -> int:
    return moment.hour * 60 + moment.minute


@dataclass(frozen=True)
class Band:
    spot_type: SpotType
    weekdays: frozenset[int]
    #: peak, day, evening, night, ...
    band: str
    start: time
    end: time
    price_per_hour: Decimal
    free_minutes: int = 0

    @property
    def length_minutes(self) -> int:
        return (_minute_of_day(self.end) - _minute_of_day(self.start)) % DAY_MINUTES or DAY_MINUTES

    def minutes_of_week(self) -> Iterator[int]:
        """Every minute of the week that this band covers; Monday 00:00 is 0."""
        for day in sorted(self.weekdays):
            first = day * DAY_MINUTES + _minute_of_day(self.start)
            for offset in range(self.length_minutes):
                yield (first + offset) % WEEK_MINUTES


class TariffError(ValueError):
    """The bands of a spot type leave a gap or overlap; ``minute`` is a minute of the week."""

    def __init__(self, problem: Literal["gap", "overlap"], minute: int) -> None:
        super().__init__(f"tariff {problem} at minute {minute} of the week")
        self.problem = problem
        self.weekday, rest = divmod(minute, DAY_MINUTES)
        self.at = time(rest // 60, rest % 60)


def week_table(bands: Iterable[Band]) -> list[Band]:
    """The band for every minute of the week; raises ``TariffError`` unless that is unique."""
    table: list[Band | None] = [None] * WEEK_MINUTES
    for band in bands:
        for minute in band.minutes_of_week():
            if table[minute] is not None:
                raise TariffError("overlap", minute)
            table[minute] = band
    for minute, band in enumerate(table):
        if band is None:
            raise TariffError("gap", minute)
    return table  # type: ignore[return-value]  # no None is left


class PriceList:
    """All bands, with a table per spot type so that a lookup is a single index."""

    def __init__(self, bands: Iterable[Band], tz: tzinfo) -> None:
        by_type: dict[SpotType, list[Band]] = {}
        for band in bands:
            by_type.setdefault(band.spot_type, []).append(band)
        if FALLBACK_TYPE not in by_type:
            raise ValueError("the regular spots need a tariff")
        self.tz = tz
        self.bands = by_type
        self._tables = {kind: week_table(kind_bands) for kind, kind_bands in by_type.items()}

    def band_at(self, spot_type: SpotType, moment: datetime) -> Band:
        local = moment.astimezone(self.tz)
        table = self._tables.get(spot_type) or self._tables[FALLBACK_TYPE]
        return table[local.weekday() * DAY_MINUTES + local.hour * 60 + local.minute]


@dataclass(frozen=True)
class Charges:
    """The settings of the price calculation (``app.core.config``)."""

    unit_minutes: int = 15
    #: Added to the band price for every hour after the booked end; 0 turns it off.
    overtime_surcharge_per_hour: Decimal = Decimal(0)
    no_show_fee: Decimal = Decimal(0)


class CostLine(BaseModel):
    band: str
    price_per_hour: Decimal
    units: int
    minutes: int
    #: Units that began after the booked end.
    overtime: bool
    amount: Decimal


class Cost(BaseModel):
    lines: list[CostLine]
    unit_minutes: int
    #: Minutes of the stay that cost nothing.
    free_minutes: int
    overtime_minutes: int
    overtime_fee: Decimal
    no_show_fee: Decimal
    total: Decimal


def price_stay(
    prices: PriceList,
    spot_type: SpotType,
    start: datetime,
    end: datetime,
    booked_end: datetime,
    charges: Charges,
) -> Cost:
    """The cost of parking from ``start`` to ``end`` on a spot booked until ``booked_end``."""
    free = prices.band_at(spot_type, start).free_minutes
    unit = timedelta(minutes=charges.unit_minutes)
    units: dict[tuple[str, Decimal, bool], int] = {}  # keeps the order of the stay
    moment = start + timedelta(minutes=free)
    while moment < end:
        band = prices.band_at(spot_type, moment)
        key = (band.band, band.price_per_hour, moment >= booked_end)
        units[key] = units.get(key, 0) + 1
        moment += unit

    hours_per_unit = Decimal(charges.unit_minutes) / 60
    lines = [
        CostLine(
            band=name,
            price_per_hour=price,
            units=count,
            minutes=count * charges.unit_minutes,
            overtime=overtime,
            amount=money(price * count * hours_per_unit),
        )
        for (name, price, overtime), count in units.items()
    ]
    overtime_minutes = sum(line.minutes for line in lines if line.overtime)
    overtime_fee = money(charges.overtime_surcharge_per_hour * overtime_minutes / 60)
    stay_minutes = max(int((end - start).total_seconds() // 60), 0)
    return Cost(
        lines=lines,
        unit_minutes=charges.unit_minutes,
        free_minutes=min(free, stay_minutes),
        overtime_minutes=overtime_minutes,
        overtime_fee=overtime_fee,
        no_show_fee=Decimal("0.00"),
        total=sum((line.amount for line in lines), overtime_fee),
    )


def no_show_cost(charges: Charges) -> Cost:
    fee = money(charges.no_show_fee)
    return _flat(charges, no_show_fee=fee, total=fee)


def nothing(charges: Charges) -> Cost:
    """A cancelled booking."""
    return _flat(charges, no_show_fee=Decimal("0.00"), total=Decimal("0.00"))


def _flat(charges: Charges, *, no_show_fee: Decimal, total: Decimal) -> Cost:
    return Cost(
        lines=[],
        unit_minutes=charges.unit_minutes,
        free_minutes=0,
        overtime_minutes=0,
        overtime_fee=Decimal("0.00"),
        no_show_fee=no_show_fee,
        total=total,
    )
