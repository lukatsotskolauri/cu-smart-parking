"""Hourly rows per zone: the features of an hour and what happened in it.

Features: weekday, hour, how many lectures start and end in that hour, and whether the day is a
holiday (all lectures cancelled). Targets: the occupancy of the zone (share of its spots with a
car, averaged over the hour) and the tariff revenue (the final cost of the bookings that ended
in that hour, in GEL).

AI area: Machine Learning
"""

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

HOUR = timedelta(hours=1)


@dataclass(frozen=True)
class LectureSlot:
    """A lecture that repeats every week, except on the cancelled dates."""

    weekday: int
    start: time
    end: time
    cancelled: frozenset[date] = frozenset()


@dataclass(frozen=True)
class Calendar:
    """What is known about an hour in advance."""

    weekday: int
    hour: int
    lectures_starting: int
    lectures_ending: int
    holiday: bool


@dataclass(frozen=True)
class ZoneHour:
    zone: str
    start: datetime
    calendar: Calendar
    occupancy: float
    revenue: float


def hour_starts(first: datetime, last: datetime) -> list[datetime]:
    """Every full hour in [first, last)."""
    start = first.replace(minute=0, second=0, microsecond=0)
    if start < first:
        start += HOUR
    count = max(0, int((last - start) / HOUR))
    return [start + HOUR * n for n in range(count)]


def lecture_counts(slots: Iterable[LectureSlot], days: Iterable[date]) -> Counter:
    """(day, hour, "start" or "end") -> number of lectures."""
    by_weekday: dict[int, list[LectureSlot]] = defaultdict(list)
    for slot in slots:
        by_weekday[slot.weekday].append(slot)
    counts: Counter = Counter()
    for day in days:
        for slot in by_weekday[day.weekday()]:
            if day not in slot.cancelled:
                counts[day, slot.start.hour, "start"] += 1
                counts[day, slot.end.hour, "end"] += 1
    return counts


def calendar_of(moment: datetime, counts: Counter, holidays: frozenset[date]) -> Calendar:
    day = moment.date()
    return Calendar(
        weekday=moment.weekday(),
        hour=moment.hour,
        lectures_starting=counts[day, moment.hour, "start"],
        lectures_ending=counts[day, moment.hour, "end"],
        holiday=day in holidays,
    )


def occupancy_by_hour(
    stays: Iterable[tuple[str, datetime, datetime]],
    capacities: dict[str, int],
    hours: Sequence[datetime],
) -> dict[tuple[str, datetime], float]:
    """(zone, hour) -> average share of the zone's spots with a car. ``stays``: (zone, enter,
    exit) of every car; an exit of None must be replaced by the end of what is known."""
    if not hours:
        return {}
    first, end = hours[0], hours[-1] + HOUR
    seconds: Counter = Counter()
    for zone, enter, leave in stays:
        enter, leave = max(enter, first), min(leave, end)
        if leave <= enter:
            continue
        hour = enter.replace(minute=0, second=0, microsecond=0)
        while hour < leave:
            overlap = min(leave, hour + HOUR) - max(enter, hour)
            seconds[zone, hour] += overlap.total_seconds()
            hour += HOUR
    return {
        (zone, hour): seconds[zone, hour] / (capacity * 3600)
        for zone, capacity in capacities.items()
        for hour in hours
    }


def revenue_by_hour(
    closed: Iterable[tuple[str, datetime, float]], hours: Sequence[datetime]
) -> dict[tuple[str, datetime], float]:
    """(zone, hour) -> money of the bookings that ended in that hour. ``closed``: (zone, when the
    final cost was fixed, final cost)."""
    wanted = set(hours)
    found: Counter = Counter()
    for zone, when, amount in closed:
        hour = when.replace(minute=0, second=0, microsecond=0)
        if hour in wanted:
            found[zone, hour] += amount
    return found


def encode(calendar: Calendar, zone: str, zones: Sequence[str]) -> list[float]:
    """One-hot zone, weekday and hour, then the lecture counts and the holiday flag. The same
    numbers work for linear regression and for gradient boosting."""
    return [
        *(float(zone == z) for z in zones),
        *(float(calendar.weekday == d) for d in range(7)),
        *(float(calendar.hour == h) for h in range(24)),
        float(calendar.lectures_starting),
        float(calendar.lectures_ending),
        float(calendar.holiday),
    ]


def feature_names(zones: Sequence[str]) -> list[str]:
    return [
        *(f"zone={z}" for z in zones),
        *(f"weekday={d}" for d in range(7)),
        *(f"hour={h}" for h in range(24)),
        "lectures_starting",
        "lectures_ending",
        "holiday",
    ]


def day_hours(day: date, tz) -> list[datetime]:
    start = datetime.combine(day, time(), tz)
    return [start + HOUR * n for n in range(24)]
