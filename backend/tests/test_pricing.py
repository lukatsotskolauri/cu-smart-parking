"""Prices of stays: bands, free minutes, rounding per started unit, overtime and no-shows."""

from dataclasses import replace
from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest

from app.core.clock import TBILISI
from app.models import SpotType
from app.services.pricing import (
    Band,
    Charges,
    PriceList,
    TariffError,
    no_show_cost,
    nothing,
    price_stay,
    week_table,
)
from app.services.tariffs import DEFAULT_BANDS, WORKDAYS

PRICES = PriceList(DEFAULT_BANDS, TBILISI)
CHARGES = Charges(unit_minutes=15, overtime_surcharge_per_hour=Decimal("1.00"))
WEDNESDAY = datetime(2026, 10, 7, tzinfo=TBILISI)
FRIDAY = datetime(2026, 10, 9, tzinfo=TBILISI)


def at(day: datetime, hours: float) -> datetime:
    return day + timedelta(hours=hours)


def cost(start, end, booked_end=None, spot_type=SpotType.REGULAR, charges=CHARGES):
    return price_stay(PRICES, spot_type, start, end, booked_end or end, charges)


def test_a_stay_in_one_band():
    # 09:00-11:00: 15 minutes free, then 7 units of 15 minutes at 2.00 per hour.
    result = cost(at(WEDNESDAY, 9), at(WEDNESDAY, 11))
    assert result.free_minutes == 15
    assert [(line.band, line.units, line.amount) for line in result.lines] == [
        ("peak", 7, Decimal("3.50"))
    ]
    assert result.total == Decimal("3.50")


def test_a_stay_across_bands_pays_each_band():
    # VIP 11:30-13:00: two units in the peak (5.00/h), four in the day band (4.00/h).
    result = cost(at(WEDNESDAY, 11.5), at(WEDNESDAY, 13), spot_type=SpotType.VIP)
    assert result.free_minutes == 0
    assert [(line.band, line.units, line.amount) for line in result.lines] == [
        ("peak", 2, Decimal("2.50")),
        ("day", 4, Decimal("4.00")),
    ]
    assert result.total == Decimal("6.50")


def test_a_band_past_midnight_belongs_to_the_day_it_starts():
    # Friday 21:30 to Saturday 08:30: evening, the workday night band, then the weekend.
    result = cost(at(FRIDAY, 21.5), at(FRIDAY, 32.5))
    assert [(line.band, line.units, line.amount) for line in result.lines] == [
        ("evening", 1, Decimal("0.25")),
        ("night", 40, Decimal("5.00")),
        ("day", 2, Decimal("0.50")),
    ]
    assert result.total == Decimal("5.75")


@pytest.mark.parametrize(
    ("minutes", "total"),
    [(0, "0.00"), (10, "0.00"), (15, "0.00"), (16, "0.50"), (30, "0.50"), (31, "1.00")],
)
def test_free_minutes_and_rounding_per_started_unit(minutes, total):
    start = at(WEDNESDAY, 9)
    assert cost(start, start + timedelta(minutes=minutes)).total == Decimal(total)


def test_free_minutes_follow_the_band_where_the_stay_starts():
    no_free = [replace(b, free_minutes=0) if b.band == "day" else b for b in DEFAULT_BANDS]
    prices = PriceList(no_free, TBILISI)
    # Starts in the peak (15 free), so the free minutes apply although it ends in the day band.
    stay = price_stay(
        prices,
        SpotType.REGULAR,
        at(WEDNESDAY, 11.75),
        at(WEDNESDAY, 12.5),
        at(WEDNESDAY, 12.5),
        CHARGES,
    )
    assert stay.free_minutes == 15
    assert stay.total == Decimal("0.75")  # 2 units of the day band at 1.50
    stay = price_stay(
        prices,
        SpotType.REGULAR,
        at(WEDNESDAY, 12),
        at(WEDNESDAY, 12.25),
        at(WEDNESDAY, 12.25),
        CHARGES,
    )
    assert (stay.free_minutes, stay.total) == (0, Decimal("0.38"))  # 1.50 / 4, rounded


def test_the_unit_is_configurable():
    hourly = replace(CHARGES, unit_minutes=60)
    # From 09:15 (after the free minutes) to 10:16: two started hours.
    assert cost(
        at(WEDNESDAY, 9), at(WEDNESDAY, 9) + timedelta(minutes=76), charges=hourly
    ).total == Decimal("4.00")


def test_late_check_out_pays_the_band_and_the_overtime_fee():
    # Booked 09:00-10:00, left at 10:30: two units after the end.
    result = cost(at(WEDNESDAY, 9), at(WEDNESDAY, 10.5), booked_end=at(WEDNESDAY, 10))
    assert [(line.units, line.overtime, line.amount) for line in result.lines] == [
        (3, False, Decimal("1.50")),
        (2, True, Decimal("1.00")),
    ]
    assert (result.overtime_minutes, result.overtime_fee) == (30, Decimal("0.50"))
    assert result.total == Decimal("3.00")
    no_fee = replace(CHARGES, overtime_surcharge_per_hour=Decimal(0))
    assert cost(
        at(WEDNESDAY, 9), at(WEDNESDAY, 10.5), at(WEDNESDAY, 10), charges=no_fee
    ).total == Decimal("2.50")


def test_leaving_early_pays_only_the_real_stay():
    assert cost(at(WEDNESDAY, 9), at(WEDNESDAY, 10), booked_end=at(WEDNESDAY, 12)).total == (
        Decimal("1.50")
    )


def test_types_without_bands_pay_the_regular_price():
    for kind in (SpotType.EV, SpotType.STAFF, SpotType.DISABLED):
        assert cost(at(WEDNESDAY, 9), at(WEDNESDAY, 11), spot_type=kind).total == Decimal("3.50")


def test_no_show_and_cancellation():
    assert no_show_cost(Charges(no_show_fee=Decimal("3"))).total == Decimal("3.00")
    assert nothing(CHARGES).total == 0


def test_the_bands_must_cover_the_week_exactly_once():
    regular = [b for b in DEFAULT_BANDS if b.spot_type == SpotType.REGULAR]
    week_table(regular)
    with pytest.raises(TariffError) as gap:
        week_table([b for b in regular if b.band != "evening"])
    assert (gap.value.problem, gap.value.weekday, gap.value.at) == ("gap", 0, time(17))
    extra = Band(SpotType.REGULAR, WORKDAYS, "x", time(11), time(13), Decimal(1))
    with pytest.raises(TariffError) as overlap:
        week_table([*regular, extra])
    assert (overlap.value.problem, overlap.value.weekday, overlap.value.at) == (
        "overlap",
        0,
        time(11),
    )


def test_a_whole_day_band():
    every_day = Band(SpotType.REGULAR, frozenset(range(7)), "flat", time(0), time(0), Decimal(2))
    prices = PriceList([every_day], TBILISI)
    stay = price_stay(
        prices, SpotType.REGULAR, at(WEDNESDAY, 23), at(WEDNESDAY, 25), at(WEDNESDAY, 25), CHARGES
    )
    assert stay.total == Decimal("4.00")


def test_regular_spots_need_a_tariff():
    with pytest.raises(ValueError, match="regular"):
        PriceList([b for b in DEFAULT_BANDS if b.spot_type == SpotType.VIP], TBILISI)
