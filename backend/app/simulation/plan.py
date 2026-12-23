"""The drivers of one run, drawn before it starts.

Everything about a driver is decided here: when they ask, when they come (early, late or
never), when they leave, whether they announce it. Only the spot is left to the policy, so
"with AI" and "without AI" serve exactly the same drivers.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from math import exp
from random import Random

from app.core.clock import TBILISI
from app.datasources.mock.config import DEFAULT_CONFIG
from app.simulation.scenarios import Scenario

#: Where drivers would like to park: the sections near the main building first.
ZONE_WISHES = {"W1": 5, "W2": 4, "C1": 2, "NE1": 1, "NE2": 1}
#: Some book a while before they come; the others when they arrive.
BOOK_AHEAD_SHARE = 0.35
BOOK_AHEAD_MINUTES = (10, 40)
#: Drivers who pay a VIP spot in advance although they are not members.
VIP_PREPAY_SHARE = 0.04
ANNOUNCE_SHARE = 0.45
ANNOUNCE_MINUTES = (5, 15)
#: A driver can come again this long after leaving.
TURNAROUND = timedelta(minutes=30)
#: Arriving earlier than this is refused by the check-in (15 minutes), so nobody tries.
MAX_EARLY = 12


@dataclass
class Driver:
    n: int
    request_at: datetime
    start: datetime
    end: datetime
    #: None: a no-show.
    arrive_at: datetime | None
    leave_at: datetime
    announce_at: datetime | None
    preferred_zone: str
    prepay_vip: bool
    #: Index into the pool of users; filled by ``assign_users``.
    user: int = -1
    booking_id: int | None = None


def _poisson(rng: Random, mean: float) -> int:
    limit, k, p = exp(-mean), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def _at(day: date, moment: time) -> datetime:
    return datetime.combine(day, moment, TBILISI)


def draw(scenario: Scenario, day: date, seed: int, zones: list[str]) -> list[Driver]:
    config = DEFAULT_CONFIG
    rng = Random(f"{scenario.key}:{seed}")
    wishes = [z for z in ZONE_WISHES if z in zones and z not in scenario.closed_zones]
    weights = [ZONE_WISHES[z] for z in wishes]
    first = _at(day, scenario.start)
    drivers: list[Driver] = []
    for minute in range(scenario.minutes):
        moment = first + timedelta(minutes=minute)
        for _ in range(_poisson(rng, scenario.rate(moment.time()))):
            lead = rng.randint(*BOOK_AHEAD_MINUTES) if rng.random() < BOOK_AHEAD_SHARE else 0
            # The booking starts when the driver means to come; it is asked for before.
            start = moment + timedelta(minutes=lead)
            request_at = moment
            stay = rng.randrange(scenario.stay_minutes[0], scenario.stay_minutes[1] + 1, 5)
            end = start + timedelta(minutes=stay)

            roll = rng.random()
            if roll < config.no_show_rate:
                arrive = None
            elif roll < config.no_show_rate + config.early_arrival_rate:
                early = min(MAX_EARLY, rng.randint(*config.early_arrival_minutes))
                arrive = max(request_at, start - timedelta(minutes=early))
            elif roll < config.no_show_rate + config.early_arrival_rate + config.late_arrival_rate:
                arrive = start + timedelta(minutes=rng.randint(*config.late_arrival_minutes))
            else:
                arrive = start + timedelta(minutes=rng.randint(0, 4))

            if rng.random() < config.overstay_rate:
                leave = end + timedelta(minutes=rng.randint(*config.overstay_minutes))
            else:
                leave = end + timedelta(minutes=rng.randint(-10, 4))
            if arrive is not None:
                leave = max(leave, arrive + timedelta(minutes=20))
            announce = None
            if arrive is not None and rng.random() < ANNOUNCE_SHARE:
                announce = max(arrive, leave - timedelta(minutes=rng.randint(*ANNOUNCE_MINUTES)))
            drivers.append(
                Driver(
                    n=len(drivers),
                    request_at=request_at,
                    start=start,
                    end=end,
                    arrive_at=arrive,
                    leave_at=leave,
                    announce_at=announce,
                    preferred_zone=rng.choices(wishes, weights)[0],
                    prepay_vip=rng.random() < VIP_PREPAY_SHARE,
                )
            )
    return drivers


def assign_users(drivers: list[Driver], pool_size: int, max_per_day: int) -> int:
    """Give every driver a user of the pool who is not parked or booked at that time, and
    returns how many users the pool needs. A user drives at most ``max_per_day`` times."""
    free_at: list[datetime] = []
    trips: list[int] = []
    for driver in sorted(drivers, key=lambda d: d.request_at):
        done = driver.leave_at if driver.arrive_at else driver.end
        for index, ready in enumerate(free_at):
            if ready <= driver.request_at and trips[index] < max_per_day:
                driver.user = index
                break
        else:
            driver.user = len(free_at)
            free_at.append(driver.request_at)
            trips.append(0)
        free_at[driver.user] = done + TURNAROUND
        trips[driver.user] += 1
    return max(pool_size, len(free_at))
