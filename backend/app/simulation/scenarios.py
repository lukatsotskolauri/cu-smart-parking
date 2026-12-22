"""The scenarios of the presentation: how many drivers come when, and what happens to the lot."""

from dataclasses import dataclass
from datetime import date, time, timedelta

from app.datasources.mock.config import DEFAULT_CONFIG


def _first_workday_after(day: date) -> date:
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


#: The seeded history ends before this day, so the lot starts empty.
SIM_DAY = _first_workday_after(DEFAULT_CONFIG.history_end + timedelta(days=1))


@dataclass(frozen=True)
class Phase:
    start: time
    end: time
    #: Drivers asking for a spot per minute, before ``Scenario.demand``.
    per_minute: float


@dataclass(frozen=True)
class MassExit:
    """A lecture ends: every car in the section leaves within a few minutes."""

    at: time
    zone: str
    within_minutes: int = 10


@dataclass(frozen=True)
class Scenario:
    key: str
    start: time
    end: time
    phases: tuple[Phase, ...]
    demand: float = 1.0
    #: Sections closed for maintenance during the whole run.
    closed_zones: tuple[str, ...] = ()
    mass_exit: MassExit | None = None
    #: How long drivers book, in minutes.
    stay_minutes: tuple[int, int] = (90, 210)

    def rate(self, at: time) -> float:
        for phase in self.phases:
            if phase.start <= at < phase.end:
                return phase.per_minute * self.demand
        return 0.0

    @property
    def minutes(self) -> int:
        return (self.end.hour * 60 + self.end.minute) - (self.start.hour * 60 + self.start.minute)


def _t(text: str) -> time:
    return time.fromisoformat(text)


MORNING = (
    Phase(_t("07:30"), _t("08:00"), 0.5),
    Phase(_t("08:00"), _t("09:15"), 0.75),
    Phase(_t("09:15"), _t("10:30"), 0.35),
)

SCENARIOS = {
    s.key: s
    for s in (
        Scenario(
            "normal",
            _t("07:30"),
            _t("18:00"),
            (
                Phase(_t("07:30"), _t("08:30"), 0.5),
                Phase(_t("08:30"), _t("10:30"), 0.8),
                Phase(_t("10:30"), _t("13:00"), 0.45),
                Phase(_t("13:00"), _t("16:00"), 0.35),
                Phase(_t("16:00"), _t("18:00"), 0.12),
            ),
        ),
        Scenario("peak", _t("07:30"), _t("10:30"), MORNING),
        Scenario("surge", _t("07:30"), _t("10:30"), MORNING, demand=2.0),
        Scenario(
            "lecture_end",
            _t("12:30"),
            _t("14:30"),
            (
                Phase(_t("12:30"), _t("13:00"), 2.6),
                Phase(_t("13:00"), _t("13:20"), 0.3),
                Phase(_t("13:20"), _t("14:30"), 0.6),
            ),
            mass_exit=MassExit(_t("13:20"), "W1"),
            stay_minutes=(80, 160),
        ),
        Scenario("zone_closed", _t("07:30"), _t("10:30"), MORNING, closed_zones=("C1",)),
    )
}
