"""What happened on the parking spots, and the timetable.

``SpotHistory.as_of`` hides everything after a moment. The mock database also contains the
"future" of the demo clock, so every prediction has to look at the history through it.

AI area: Uncertainty
"""

from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta


@dataclass(frozen=True)
class Visit:
    """A car on a spot; ``exit`` is None while it is there."""

    enter: datetime
    exit: datetime | None = None
    #: When the driver pressed "leaving soon", and when they said they would leave.
    announced_at: datetime | None = None
    leaving_at: datetime | None = None
    #: Planned end, if the car came with a booking.
    booking_end: datetime | None = None
    #: Planned start of that booking: how punctual the driver was on arrival.
    booking_start: datetime | None = None


@dataclass(frozen=True)
class Reservation:
    """A booking until the car arrives; ``closed_at`` is the arrival, cancellation or no-show."""

    user_id: int
    made_at: datetime
    start: datetime
    end: datetime
    closed_at: datetime | None = None
    was_no_show: bool = False


@dataclass(frozen=True)
class SpotHistory:
    spot_id: int
    zone: str
    #: Both in chronological order.
    visits: tuple[Visit, ...] = ()
    reservations: tuple[Reservation, ...] = ()
    #: ``regular``, ``vip``, ``disabled``, ``staff`` or ``ev``: who may park here.
    spot_type: str = "regular"

    def as_of(self, now: datetime) -> "SpotHistory":
        def visible(moment: datetime | None) -> datetime | None:
            return moment if moment is not None and moment <= now else None

        visits = []
        for v in self.visits:
            if v.enter > now:
                break
            announced = visible(v.announced_at)
            leaving_at = v.leaving_at if announced else None
            visits.append(
                replace(v, exit=visible(v.exit), announced_at=announced, leaving_at=leaving_at)
            )
        reservations = tuple(
            replace(r, closed_at=visible(r.closed_at), was_no_show=False)
            for r in self.reservations
            if r.made_at <= now
        )
        return replace(self, visits=tuple(visits), reservations=reservations)

    def by_day(self, days: Iterable[date]) -> Iterator[tuple[date, "SpotHistory"]]:
        """The history split into days, which makes many lookups fast."""
        visits: dict[date, list[Visit]] = defaultdict(list)
        reservations: dict[date, list[Reservation]] = defaultdict(list)
        for v in self.visits:
            for day in _dates(v.enter, v.exit or v.enter):
                visits[day].append(v)
        for r in self.reservations:
            for day in _dates(r.start, r.end):
                reservations[day].append(r)
        for day in days:
            yield (
                day,
                replace(
                    self,
                    visits=tuple(visits.get(day, ())),
                    reservations=tuple(reservations.get(day, ())),
                ),
            )

    def on(self, day: date) -> "SpotHistory":
        ((_, history),) = self.by_day([day])
        return history

    def visit_at(self, moment: datetime) -> Visit | None:
        index = bisect_right(self.visits, moment, key=lambda v: v.enter) - 1
        if index < 0:
            return None
        visit = self.visits[index]
        return visit if visit.exit is None or visit.exit > moment else None

    def reservation_at(self, moment: datetime) -> Reservation | None:
        """The booking that holds the empty spot at this moment."""
        for r in self.reservations:
            if (
                r.start <= moment < r.end
                and r.made_at <= moment
                and (r.closed_at is None or r.closed_at > moment)
            ):
                return r
        return None

    def is_free_at(self, moment: datetime) -> bool:
        return self.visit_at(moment) is None and self.reservation_at(moment) is None


#: Drivers come back to their car within about this time after a lecture.
JUST_ENDED_MINUTES = 20


@dataclass(frozen=True)
class Timetable:
    """When lectures end, by weekday (minutes after midnight), and the days without any."""

    ends: dict[int, tuple[int, ...]] = field(default_factory=dict)
    days_off: frozenset[date] = frozenset()

    def is_day_off(self, day: date) -> bool:
        return day in self.days_off or not self.ends.get(day.weekday())

    def phase(self, moment: datetime) -> str:
        """How long until the next lecture ends, in classes."""
        if self.is_day_off(moment.date()):
            return "none"
        minute = moment.hour * 60 + moment.minute
        waits = [end - minute for end in self.ends[moment.weekday()]]
        if any(-JUST_ENDED_MINUTES < wait <= 0 for wait in waits):
            return "just_ended"
        wait = min((w for w in waits if w > 0), default=None)
        if wait is None:
            return "none"
        return "0-15" if wait <= 15 else "15-30" if wait <= 30 else "30-60" if wait <= 60 else "60+"


PHASES = ("just_ended", "0-15", "15-30", "30-60", "60+", "none")


def days_between(start: date, end: date) -> list[date]:
    """[start, end)"""
    return [start + timedelta(days=n) for n in range((end - start).days)]


def _dates(start: datetime, end: datetime) -> list[date]:
    return days_between(start.date(), end.date() + timedelta(days=1))
