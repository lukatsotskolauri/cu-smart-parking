"""The chance that a spot is free for a driver at a moment in the near future.

It multiplies three things that have to go well:

1. a car that is on the spot now has left,
2. nobody else's booking holds the spot,
3. nobody has taken the spot in the meantime.

AI area: Uncertainty
"""

from bisect import bisect_right
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from app.ai.probability.free_soon import (
    DEFAULT_TOLERANCE,
    FREED_FEATURES,
    HORIZONS,
    TAKEN_FEATURES,
    SoonModel,
    arrival_of,
    conditions_at,
    freed_samples,
    taken_samples,
)
from app.ai.probability.history import Reservation, SpotHistory, Timetable, Visit
from app.ai.probability.hmm import HiddenMarkovModel
from app.ai.probability.spot_hmm import FREE, STATES, observe, steps_until, train_hmm

MINUTE = timedelta(minutes=1)
#: Enough for stable matrices: 132 spots with 144 steps per day. One HMM for all spot types: one
#: per type was not better on the held-out weeks.
HMM_WORKDAYS = 20


class Delays:
    """How many minutes after a known time drivers left (negative = before it)."""

    #: With fewer similar cases the answer would be a guess.
    MIN_CASES = 20

    def __init__(self, minutes: Collection[float]) -> None:
        self.minutes = sorted(minutes)

    def _later_than(self, delay: float) -> int:
        return len(self.minutes) - bisect_right(self.minutes, delay)

    def gone_by(self, delay: float, still_there_at: float | None = None) -> float | None:
        """P(left by ``delay`` | still there at ``still_there_at``); None without enough cases."""
        cases = len(self.minutes) if still_there_at is None else self._later_than(still_there_at)
        if cases < self.MIN_CASES:
            return None
        # Laplace smoothing.
        return (cases - self._later_than(delay) + 1) / (cases + 2)


@dataclass(frozen=True)
class SpotModels:
    timetable: Timetable
    freed: SoonModel
    taken: SoonModel
    hmm: HiddenMarkovModel
    after_booking_end: Delays
    after_announced_time: Delays
    no_show_rate: float
    #: ``PUNCTUALITY_TOLERANCE_MINUTES``: when an arrival counts as on time.
    tolerance: int = DEFAULT_TOLERANCE


@dataclass(frozen=True)
class Chance:
    probability: float
    #: The three factors; None if there is no such obstacle.
    car_gone: float | None
    booking_gone: float | None
    not_taken: float | None


def train(
    histories: Sequence[SpotHistory],
    timetable: Timetable,
    zones: Sequence[str],
    days: Sequence[date],
    tz,
    *,
    tolerance: int = DEFAULT_TOLERANCE,
    freed_features: Sequence[str] = FREED_FEATURES,
    taken_features: Sequence[str] = TAKEN_FEATURES,
) -> SpotModels:
    """Learn from these days only. The features can be chosen to compare with Step 7."""
    freed, taken = SoonModel(zones, freed_features), SoonModel(zones, taken_features)
    freed_counts = freed_samples(histories, days, timetable, tz, tolerance)
    taken_counts = taken_samples(histories, days, timetable, tz)
    for horizon in HORIZONS:
        freed.learn(horizon, freed_counts[horizon])
        taken.learn(horizon, taken_counts[horizon])

    wanted = set(days)
    visits = [v for h in histories for v in h.visits if v.exit and v.exit.date() in wanted]
    bookings = [
        r for h in histories for r in h.reservations if r.closed_at and r.start.date() in wanted
    ]
    no_shows = sum(r.was_no_show for r in bookings)
    workdays = [day for day in days if not timetable.is_day_off(day)][-HMM_WORKDAYS:]
    return SpotModels(
        timetable=timetable,
        freed=freed,
        taken=taken,
        hmm=train_hmm(histories, workdays, tz),
        after_booking_end=Delays(
            [(v.exit - v.booking_end) / MINUTE for v in visits if v.booking_end]
        ),
        after_announced_time=Delays(
            [(v.exit - v.leaving_at) / MINUTE for v in visits if v.leaving_at]
        ),
        no_show_rate=(no_shows + 1) / (len(bookings) + 2),
        tolerance=tolerance,
    )


def within(p15: float, p30: float, minutes: float) -> float:
    """From the chances for 15 and 30 minutes to any other time.

    Between and beyond them the chance per minute is taken as constant.
    """
    stays15 = 1 - p15
    stays30 = min(1 - p30, stays15)
    if minutes <= 15:
        return 1 - stays15 ** (minutes / 15)
    return 1 - stays15 * (stays30 / stays15) ** ((minutes - 15) / 15)


def _soon(
    models: SpotModels,
    model: SoonModel,
    history: SpotHistory,
    now: datetime,
    minutes: float,
    visit: Visit | None = None,
) -> float:
    leaving = visit is not None and visit.announced_at is not None
    arrival = arrival_of(visit, models.tolerance) if visit else "no_booking"
    conditions = conditions_at(
        now, models.timetable, history.zone, leaving, history.spot_type, arrival
    )
    return within(*(model.probability(conditions, h) for h in HORIZONS), minutes)


def current_belief(models: SpotModels, history: SpotHistory, now: datetime) -> list[float]:
    """P(state now), from everything observed today."""
    today = history.on(now.date())
    return models.hmm.forward([observe(today, moment) for moment in steps_until(now)])[-1]


def hmm_free(models: SpotModels, history: SpotHistory, now: datetime, minutes: float) -> float:
    """What the HMM alone says, between two steps by interpolation."""
    belief = current_belief(models, history, now)
    free = STATES.index(FREE)
    whole, rest = divmod(minutes / 5, 1)
    before = models.hmm.predict(belief, int(whole))
    after = models.hmm.predict(before)
    return before[free] * (1 - rest) + after[free] * rest


def _car_gone(
    models: SpotModels, history: SpotHistory, visit: Visit, now: datetime, at: datetime
) -> float:
    if visit.leaving_at is not None:
        known, delays = visit.leaving_at, models.after_announced_time
    elif visit.booking_end is not None:
        known, delays = visit.booking_end, models.after_booking_end
    else:
        known, delays = None, None
    if known is not None:
        # On held-out weeks this alone was better than any mix with the two models below.
        by_plan = delays.gone_by((at - known) / MINUTE, (now - known) / MINUTE)
        if by_plan is not None:
            return by_plan
    minutes = (at - now) / MINUTE
    bayes = _soon(models, models.freed, history, now, minutes, visit)
    return (bayes + hmm_free(models, history, now, minutes)) / 2


def _booking_gone(models: SpotModels, r: Reservation, at: datetime, grace: timedelta) -> float:
    """Somebody else's booking that starts before ``at``: a no-show, or they have left again."""
    no_show = models.no_show_rate if at >= min(r.start + grace, r.end) else 0.0
    left = models.after_booking_end.gone_by((at - r.end) / MINUTE) if at > r.start else None
    if left is None:
        left = float(at >= r.end)
    return no_show + (1 - no_show) * left


def chance_free(
    models: SpotModels,
    history: SpotHistory,
    now: datetime,
    at: datetime,
    *,
    grace: timedelta,
    user_id: int | None = None,
) -> Chance:
    """``history`` may contain the future of the demo clock; it is not looked at."""
    history = history.as_of(now)
    visit = history.visit_at(now)
    own = any(
        r.user_id == user_id and r.closed_at is None and r.start <= at < r.end
        for r in history.reservations
    )
    car_gone = _car_gone(models, history, visit, now, at) if visit else None

    booking_gone = None
    for r in history.reservations:
        if r.closed_at is None and r.start <= at and now < r.end and r.user_id != user_id:
            booking_gone = (booking_gone or 1.0) * _booking_gone(models, r, at, grace)

    not_taken = None
    if visit is None and booking_gone is None and not own:
        # Nobody can take a spot that is booked.
        not_taken = 1 - _soon(models, models.taken, history, now, (at - now) / MINUTE)

    probability = 1.0
    for factor in (car_gone, booking_gone, not_taken):
        if factor is not None:
            probability *= factor
    return Chance(probability, car_gone, booking_gone, not_taken)
