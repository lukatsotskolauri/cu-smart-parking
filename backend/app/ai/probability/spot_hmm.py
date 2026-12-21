"""The HMM of a single parking spot, in steps of five minutes.

Hidden is what the driver is about to do: ``leaving_soon`` means that the car will be gone
within 15 minutes, whether or not the driver pressed the button. The history tells the true
states, so the matrices are simply counted.

AI area: Uncertainty
"""

from collections.abc import Iterable, Sequence
from datetime import date, datetime, time, timedelta

from app.ai.probability.history import SpotHistory
from app.ai.probability.hmm import HiddenMarkovModel

FREE, OCCUPIED, LEAVING_SOON = STATES = ("free", "occupied", "leaving_soon")
SYMBOLS = (
    "arrived",
    "left",
    "empty",
    "booked",  # empty, but a booking holds the spot
    # A car is there. News is reported once, when it happens: an HMM takes observations as
    # independent, so repeating the same fact in every step would count it many times.
    "announced",  # its driver pressed "leaving soon"
    "booking_ending",  # its booking ends in 30 minutes
    "booking_over",
    "parked_1h",  # that long since its arrival
    "parked_3h",
    "parked_5h",
    "nothing_new",
)
STEP = timedelta(minutes=5)
LEAVING_WINDOW = timedelta(minutes=15)
BOOKING_NOTICE = timedelta(minutes=30)
DAY_START, DAY_END = time(8), time(20)


def day_steps(day: date, tz, until: datetime | None = None) -> list[datetime]:
    """The ends of the steps of a day, not after ``until``."""
    start, end = (datetime.combine(day, t, tz) for t in (DAY_START, DAY_END))
    if until is not None:
        end = min(end, until)
    return [start + STEP * n for n in range(1, (end - start) // STEP + 1)]


def steps_until(now: datetime) -> list[datetime]:
    """Steps since the morning that end exactly now, so that the latest event counts at once."""
    start = datetime.combine(now.date(), DAY_START, now.tzinfo)
    count = max((now - start) // STEP, 1)
    return [now - STEP * n for n in reversed(range(count))]


def observe(history: SpotHistory, moment: datetime) -> str:
    """What the system knew at ``moment`` about the five minutes before it."""
    since = moment - STEP
    visit = history.visit_at(moment)
    if visit is None:
        if any(v.exit is not None and since < v.exit <= moment for v in history.visits):
            return "left"
        return "booked" if history.reservation_at(moment) else "empty"
    if visit.enter > since:
        return "arrived"
    news = [("announced", visit.announced_at)]
    if visit.booking_end is not None:
        news += [
            ("booking_ending", visit.booking_end - BOOKING_NOTICE),
            ("booking_over", visit.booking_end),
        ]
    news += [(f"parked_{hours}h", visit.enter + timedelta(hours=hours)) for hours in (1, 3, 5)]
    for symbol, when in news:
        if when is not None and since < when <= moment:
            return symbol
    return "nothing_new"


def true_state(history: SpotHistory, moment: datetime) -> str:
    """Known only afterwards."""
    visit = history.visit_at(moment)
    if visit is None:
        return FREE
    is_leaving = visit.exit is not None and visit.exit - moment <= LEAVING_WINDOW
    return LEAVING_SOON if is_leaving else OCCUPIED


def train_hmm(histories: Iterable[SpotHistory], days: Sequence[date], tz) -> HiddenMarkovModel:
    grid = {day: day_steps(day, tz) for day in days}

    def sequences():
        for history in histories:
            for day, today in history.by_day(days):
                yield [(true_state(today, m), observe(today, m)) for m in grid[day]]

    return HiddenMarkovModel.estimate(STATES, SYMBOLS, sequences())
