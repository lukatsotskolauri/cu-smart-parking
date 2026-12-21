"""Bayes models for the next 15 or 30 minutes of a spot.

``FreeSoon``  a car is there: will it be gone within the horizon?
``TakenSoon`` the spot is free and not booked: will it be taken by the end of the horizon?

The second one looks at half hours, because arrivals change much between 9:00 and 9:30. It does
not use the end of the lectures: that says nothing about arrivals.

AI area: Uncertainty
"""

from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta
from math import inf

from app.ai.probability.history import PHASES, SpotHistory, Timetable
from app.ai.probability.naive_bayes import NaiveBayes

HORIZONS = (15, 30)
MINUTE = timedelta(minutes=1)
MINUTES_PER_DAY = 24 * 60
#: How often the history is sampled.
FREED_EVERY = timedelta(minutes=10)
TAKEN_EVERY = timedelta(minutes=20)


@dataclass(frozen=True)
class Conditions:
    weekday: int
    hour: int
    #: Half hours since midnight.
    half_hour: int
    #: See ``Timetable.phase``.
    lecture: str
    leaving_soon: bool
    zone: str


def conditions_at(
    moment: datetime, timetable: Timetable, zone: str, leaving_soon: bool
) -> Conditions:
    return Conditions(
        weekday=moment.weekday(),
        hour=moment.hour,
        half_hour=moment.hour * 2 + moment.minute // 30,
        lecture=timetable.phase(moment),
        leaving_soon=leaving_soon,
        zone=zone,
    )


FREED_FEATURES = ("weekday", "hour", "lecture", "leaving_soon", "zone")
TAKEN_FEATURES = ("weekday", "half_hour", "zone")


class SoonModel:
    """One Naive Bayes per horizon."""

    def __init__(self, zones: Sequence[str], features: Sequence[str]) -> None:
        values = {
            "weekday": range(7),
            "hour": range(24),
            "half_hour": range(48),
            "lecture": PHASES,
            "leaving_soon": (False, True),
            "zone": tuple(zones),
        }
        used = {name: values[name] for name in features}
        self.by_horizon = {h: NaiveBayes(used) for h in HORIZONS}

    def learn(self, horizon: int, samples: Counter[tuple[Conditions, bool]]) -> None:
        for (conditions, answer), times in samples.items():
            self.by_horizon[horizon].add(asdict(conditions), answer, times)

    def probability(self, conditions: Conditions, horizon: int) -> float:
        return self.by_horizon[horizon].probability(asdict(conditions))


def sample_times(day: date, tz, every: timedelta) -> list[datetime]:
    """Around the clock: for hours without any data, smoothing alone would decide."""
    start = datetime.combine(day, time(), tz)
    return [start + every * n for n in range(timedelta(days=1) // every)]


def freed_samples(
    histories: Iterable[SpotHistory], days: Sequence[date], timetable: Timetable, tz
) -> dict[int, Counter[tuple[Conditions, bool]]]:
    """Every moment with a car on a spot, and whether it left within each horizon."""
    samples: dict[int, Counter] = {h: Counter() for h in HORIZONS}
    grid = {day: sample_times(day, tz, FREED_EVERY) for day in days}
    # The conditions are the same for all spots of a zone, so work them out only once.
    known: dict[tuple[datetime, str, bool], Conditions] = {}
    for history in histories:
        for visit in history.visits:
            times = grid.get(visit.enter.date())
            if times is None or visit.exit is None:
                continue
            for moment in times[bisect_right(times, visit.enter) : bisect_right(times, visit.exit)]:
                if moment >= visit.exit:
                    break
                announced = visit.announced_at is not None and visit.announced_at <= moment
                key = (moment, history.zone, announced)
                if key not in known:
                    known[key] = conditions_at(moment, timetable, history.zone, announced)
                left_in = (visit.exit - moment) / timedelta(minutes=1)
                for horizon in HORIZONS:
                    samples[horizon][known[key], left_in <= horizon] += 1
    return samples


def taken_samples(
    histories: Iterable[SpotHistory], days: Sequence[date], timetable: Timetable, tz
) -> dict[int, Counter[tuple[Conditions, bool]]]:
    """Every moment with a free spot that nobody was known to need at the end of the horizon."""
    samples: dict[int, Counter] = {h: Counter() for h in HORIZONS}
    step = TAKEN_EVERY // MINUTE
    # (zone, day, minute) -> (free spots, how many of them were taken), by horizon
    counts = {h: defaultdict(lambda: [0, 0]) for h in HORIZONS}
    # Most of the day nothing happens on a spot. Those moments are only counted, not looked at.
    spots: Counter[tuple[str, date]] = Counter()
    looked_at: Counter[tuple[str, date, int]] = Counter()
    for history in histories:
        for day, today in history.by_day(days):
            holds, booked = _holds(today, datetime.combine(day, time(), tz))
            spots[history.zone, day] += 1
            starts = [start for start, _ in holds] + [start for _, _, start, _ in booked]
            ends = [end for _, end in holds] + [end for _, _, _, end in booked]
            first = min(starts, default=0) - max(HORIZONS)
            last = max(ends, default=0)
            for minute in range(0, MINUTES_PER_DAY, step):
                if minute < first or minute >= last:
                    continue
                looked_at[history.zone, day, minute] += 1
                if any(start <= minute < end for start, end in holds):
                    continue
                for horizon in HORIZONS:
                    later = minute + horizon
                    if any(
                        made <= minute < closed and start <= later < end
                        for made, closed, start, end in booked
                    ):
                        continue
                    count = counts[horizon][history.zone, day, minute]
                    count[0] += 1
                    count[1] += any(start <= later < end for start, end in holds)
    for (zone, day), number in spots.items():
        for minute in range(0, MINUTES_PER_DAY, step):
            moment = datetime.combine(day, time(), tz) + minute * MINUTE
            conditions = conditions_at(moment, timetable, zone, False)
            quiet = number - looked_at[zone, day, minute]
            for horizon in HORIZONS:
                free, taken = counts[horizon].get((zone, day, minute), (0, 0))
                samples[horizon][conditions, True] += taken
                samples[horizon][conditions, False] += quiet + free - taken
    return samples


def _holds(today: SpotHistory, midnight: datetime):
    """When the spot was not free, and its bookings, in minutes since midnight.

    Plain numbers, because millions of moments are compared with them.
    """

    def minutes(moment: datetime | None) -> float:
        return inf if moment is None else (moment - midnight) / MINUTE

    booked = [
        (minutes(r.made_at), minutes(r.closed_at), minutes(r.start), minutes(r.end))
        for r in today.reservations
    ]
    holds = [(minutes(v.enter), minutes(v.exit)) for v in today.visits]
    holds += [(max(made, start), min(closed, end)) for made, closed, start, end in booked]
    return holds, booked
