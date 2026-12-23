"""The parking assistant: an agent with an explicit perceive -> decide -> act loop.

It is not an AI area of its own: it connects the areas. Described as in the course (PEAS):

- **Performance measure.** The driver is well served when, at every lecture, they hold a spot
  that the rules allow, close to the main building, at a low price, and when no spot that they
  will not use stays blocked (a no-show costs them a fee and trust points and takes the spot from
  somebody else). Every possible action gets a utility from 0 to 1, an estimate of how much it adds
  to this measure; the agent recommends the actions with the highest utility.
- **Environment.** The campus: lots, sections and spots, other drivers, the clock, the tariffs,
  the driver's lectures and the university timetable. Partly observable (the agent sees the
  occupancy now, not later: the future comes only from the models), stochastic (drivers come and
  go), dynamic, and sequential (a booking now changes what is possible later).
- **Actuators.** It recommends; the driver confirms. Actions: book a spot for the next lectures,
  park now, check in, release a booking whose lecture was cancelled. A confirmed action goes
  through the usual endpoints, which check everything again.
- **Sensors (percepts).** The occupancy now, the forecast of the sections, the driver's schedule
  with its cancellations, their live bookings, their trust score and their notifications.

Deciding uses the modules of the areas, through :class:`Tools`:

- Search: A* finds the spot (driving, congestion, walking); Minimax with alpha-beta pruning
  picks the section that is safest at peak hours, if the other drivers take the spots that hurt
  us most.
- Machine Learning: the regression forecast is the congestion that A* expects at a later start.
- Uncertainty: naive Bayes and the HMM estimate whether the spot would still be free without a
  booking (only up to 3 hours ahead).
- Knowledge: forward chaining in the knowledge base decides whether the booking is allowed, and
  what a no-show would cost in trust points.

This module is pure Python: the service in ``app.services.agent`` gathers the percepts and
provides the tools.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from math import exp
from typing import Literal, Protocol

from app.core.explanation import Explanation

Area = Literal["search", "knowledge", "uncertainty", "machine_learning", "neural_networks", "nlp"]


class Kind(StrEnum):
    RELEASE = "release"
    CHECK_IN = "check_in"
    BOOK = "book"
    PARK_NOW = "park_now"


# --- percepts ---


@dataclass(frozen=True)
class Need:
    """Lectures of one day that need a booking, and none covers them yet."""

    day: date
    start: datetime
    end: datetime
    titles: tuple[str, ...]


@dataclass(frozen=True)
class Held:
    """A live booking of the driver."""

    booking_id: int
    spot_id: int
    spot_code: str
    spot_type: str
    start: datetime
    end: datetime
    checked_in: bool
    check_in_deadline: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class Notice:
    """A booking made for a lecture that was cancelled."""

    booking_id: int
    title: str
    day: date


@dataclass(frozen=True)
class Percepts:
    now: datetime
    #: Share of taken spots, of the campus and of every section.
    campus_load: float
    zone_load: dict[str, float]
    #: The expected share of taken spots per section at the hours the needs start; empty if the
    #: models are not trained.
    forecast: dict[datetime, dict[str, float]]
    needs: tuple[Need, ...]
    bookings: tuple[Held, ...]
    trust_score: int
    notices: tuple[Notice, ...]


# --- what the tools answer ---


@dataclass(frozen=True)
class ZoneAdvice:
    zone: str
    #: Chance of finding the section full in the worst case, 0 to 1.
    risk: float


@dataclass(frozen=True)
class SpotPick:
    spot_id: int
    spot_code: str
    zone_code: str
    spot_type: str
    walk_m: float
    distance_m: float


@dataclass(frozen=True)
class Permission:
    allowed: bool
    explanation: Explanation
    #: The error key of the most important reason, if refused.
    error_key: str | None = None
    error_params: dict = field(default_factory=dict)


class Tools(Protocol):
    """The modules of the areas, as the agent uses them."""

    def is_peak(self, start: datetime, end: datetime) -> bool: ...

    def safest_zone(self, start: datetime, end: datetime) -> ZoneAdvice | None:
        """Minimax / alpha-beta; None if no section has a free spot."""

    def best_spot(
        self, start: datetime, end: datetime, zone: str | None, loads: dict[str, float] | None
    ) -> SpotPick | None:
        """A*; None if nothing is free."""

    def can_book(self, spot_type: str, start: datetime, end: datetime) -> Permission:
        """Forward chaining in the knowledge base."""

    def chance_free(self, spot_id: int, at: datetime) -> float | None:
        """Naive Bayes + HMM; None when ``at`` is too far ahead to say."""

    def no_show_points(self, booking: Held) -> int:
        """Trust points a no-show would cost (negative), from the knowledge base."""

    def price(self, spot_type: str, start: datetime, end: datetime) -> Decimal:
        """The tariffs, if the driver comes and leaves on time."""


# --- actions ---


@dataclass(frozen=True)
class Contribution:
    """What one algorithm found for a recommendation."""

    area: Area
    method: str
    finding: Explanation


@dataclass(frozen=True)
class Action:
    """What one tap does: an API call, or a page of the app."""

    method: Literal["POST", "DELETE", "GET"]
    url: str
    body: dict | None = None


@dataclass(frozen=True)
class Recommendation:
    kind: Kind
    #: The agent's estimate of how much this adds to the performance measure, 0 to 1.
    utility: float
    title: Explanation
    explanation: Explanation
    contributions: tuple[Contribution, ...]
    #: What it costs, estimated with the tariffs.
    price: Decimal
    start: datetime | None = None
    end: datetime | None = None
    spot_id: int | None = None
    spot_code: str | None = None
    zone_code: str | None = None
    booking_id: int | None = None
    #: None: nothing to tap, e.g. the rules forbid the booking.
    action: Action | None = None


# --- the agent ---

#: Check-in is recommended this long before the start.
CHECK_IN_AHEAD = timedelta(minutes=30)
#: Parking now is offered for this long when nothing else is planned.
PARK_NOW = timedelta(hours=2)


class ParkingAssistant:
    """One step of the loop: :meth:`decide` maps percepts to the best actions."""

    def __init__(self, tools: Tools, limit: int = 3) -> None:
        self.tools = tools
        self.limit = limit

    def decide(self, percepts: Percepts) -> list[Recommendation]:
        candidates: list[Recommendation] = []
        noticed = {n.booking_id for n in percepts.notices}
        for notice in percepts.notices:
            held = next((b for b in percepts.bookings if b.booking_id == notice.booking_id), None)
            if held is not None and not held.checked_in:
                candidates.append(self._release(notice, held))
        for held in percepts.bookings:
            if held.booking_id not in noticed and self._check_in_due(held, percepts.now):
                candidates.append(self._check_in(held, percepts.now))
        for need in percepts.needs[: self.limit]:
            candidates.append(self.plan_need(need, percepts))
        if not percepts.needs and not percepts.bookings:
            if found := self._park_now(percepts):
                candidates.append(found)
        candidates.sort(key=lambda r: (-r.utility, r.start or percepts.now))
        return candidates[: self.limit]

    # --- release a booking whose lecture was cancelled ---

    def _release(self, notice: Notice, held: Held) -> Recommendation:
        points = self.tools.no_show_points(held)
        price = self.tools.price(held.spot_type, held.start, held.end)
        day = _day(notice.day)
        return Recommendation(
            kind=Kind.RELEASE,
            # The more trust a no-show would cost, the more releasing matters.
            utility=round(0.85 + 0.1 * min(1.0, -points / 20), 3),
            title=Explanation(ka=f"გაათავისუფლეთ {held.spot_code}", en=f"Release {held.spot_code}"),
            explanation=Explanation(
                ka=f"ლექცია „{notice.title}“ ({day[0]}) გაუქმდა. თუ ადგილი არ გჭირდებათ, "
                f"გაუქმება უფასოა და ადგილი სხვას დარჩება.",
                en=f"Your lecture “{notice.title}” ({day[1]}) was cancelled. If you do not "
                "need the spot, releasing it costs nothing and leaves it to somebody else.",
            ),
            contributions=(
                Contribution(
                    "knowledge",
                    "forward_chaining",
                    Explanation(
                        ka=f"ცოდნის ბაზა: გამოუცხადებლობა ნდობის ქულას {points}-ით შეცვლის "
                        f"და ჯავშანი {_ka_money(price)} ღირს.",
                        en=f"Knowledge base: a no-show would change your trust score by "
                        f"{points} points; the booking is worth {price} ₾.",
                    ),
                ),
            ),
            price=price,
            start=held.start,
            end=held.end,
            spot_id=held.spot_id,
            spot_code=held.spot_code,
            booking_id=held.booking_id,
            action=Action("DELETE", f"/api/bookings/{held.booking_id}"),
        )

    # --- check in ---

    @staticmethod
    def _check_in_due(held: Held, now: datetime) -> bool:
        return (
            not held.checked_in
            and held.start - CHECK_IN_AHEAD <= now
            and (held.check_in_deadline is None or now < held.check_in_deadline)
        )

    def _check_in(self, held: Held, now: datetime) -> Recommendation:
        points = self.tools.no_show_points(held)
        price = self.tools.price(held.spot_type, held.start, held.end)
        deadline = held.check_in_deadline
        soon = deadline is not None and deadline - now <= timedelta(minutes=15)
        until = f"{deadline:%H:%M}" if deadline else ""
        return Recommendation(
            kind=Kind.CHECK_IN,
            utility=1.0 if soon else 0.8,
            title=Explanation(
                ka=f"დარეგისტრირდით {held.spot_code}-ზე", en=f"Check in at {held.spot_code}"
            ),
            explanation=Explanation(
                ka=f"ჯავშანი {held.start:%H:%M}-ზე იწყება. დარეგისტრირდით {until}-მდე, "
                "თორემ ადგილი გათავისუფლდება.",
                en=f"Your booking starts at {held.start:%H:%M}. Check in by {until}, or the "
                "spot is released.",
            ),
            contributions=(
                Contribution(
                    "knowledge",
                    "forward_chaining",
                    Explanation(
                        ka=f"ცოდნის ბაზა: გამოუცხადებლობა ნდობის ქულას {points}-ით შეცვლის.",
                        en=f"Knowledge base: a no-show would change your trust score by "
                        f"{points} points.",
                    ),
                ),
            ),
            price=price,
            start=held.start,
            end=held.end,
            spot_id=held.spot_id,
            spot_code=held.spot_code,
            booking_id=held.booking_id,
            action=Action("GET", "/bookings"),
        )

    # --- book for lectures ---

    def plan_need(self, need: Need, percepts: Percepts) -> Recommendation:
        """A booking for these lectures: also what the schedule page suggests."""
        titles = ", ".join(need.titles)
        day = _day(need.day, percepts.now.date())
        period = f"{need.start:%H:%M}–{need.end:%H:%M}"
        why = Explanation(
            ka=f"{day[0]}: {titles}. ჯავშანი {period}.",
            en=f"{day[1]}: {titles}. A booking {period}.",
        )
        found = self._plan(need.start, need.end, percepts, why)
        if isinstance(found, Explanation):
            return Recommendation(
                kind=Kind.BOOK,
                utility=0.2,
                title=Explanation(ka="ადგილი არ არის", en="No spot free"),
                explanation=found,
                contributions=(),
                price=Decimal("0"),
                start=need.start,
                end=need.end,
            )
        return found

    def _park_now(self, percepts: Percepts) -> Recommendation | None:
        start = percepts.now.replace(second=0, microsecond=0)
        why = Explanation(
            ka="დღეს ლექციები აღარ გაქვთ: ადგილი ახლავე, 2 საათით.",
            en="No more lectures today: a spot now, for 2 hours.",
        )
        found = self._plan(start, start + PARK_NOW, percepts, why, now=True)
        return None if isinstance(found, Explanation) else found

    def _plan(
        self,
        start: datetime,
        end: datetime,
        percepts: Percepts,
        why: Explanation,
        now: bool = False,
    ) -> Recommendation | Explanation:
        """Minimax for the section at peak hours, A* for the spot (with the forecast), the
        knowledge base for the permission, Bayes and the HMM for the chance, the tariffs for the
        price."""
        steps: list[Contribution] = []
        zone = None
        risk = None
        if self.tools.is_peak(start, end):
            advice = self.tools.safest_zone(start, end)
            if advice is not None:
                zone, risk = advice.zone, advice.risk
                steps.append(Contribution("search", "minimax_alpha_beta", _minimax(zone, risk)))

        hour = start.replace(minute=0, second=0, microsecond=0)
        loads = None if now else percepts.forecast.get(hour)
        if loads:
            busy = max(loads, key=lambda code: loads[code])
            steps.append(
                Contribution(
                    "machine_learning",
                    "regression",
                    Explanation(
                        ka=f"რეგრესია: {hour:%H}:00-ზე ყველაზე დატვირთული იქნება {busy} "
                        f"({loads[busy]:.0%}); A* ამას ითვალისწინებს.",
                        en=f"Regression: at {hour:%H}:00 section {busy} will be the busiest "
                        f"({loads[busy]:.0%}); A* takes this into account.",
                    ),
                )
            )

        spot = self.tools.best_spot(start, end, zone, loads)
        if spot is None and zone is not None:
            spot = self.tools.best_spot(start, end, None, loads)
        if spot is None:
            return Explanation(
                ka=f"{why.ka} ამ დროისთვის თავისუფალი ადგილი არ მოიძებნა.",
                en=f"{why.en} No spot is free for that time.",
            )
        steps.append(
            Contribution(
                "search",
                "astar",
                Explanation(
                    ka=f"A*: {spot.spot_code} შესასვლელიდან {round(spot.distance_m)} მ-ია, "
                    f"მთავარ კორპუსამდე {round(spot.walk_m)} მ ფეხით.",
                    en=f"A*: {spot.spot_code} is {round(spot.distance_m)} m from the entrance "
                    f"and {round(spot.walk_m)} m on foot from the main building.",
                ),
            )
        )

        permission = self.tools.can_book(spot.spot_type, start, end)
        steps.append(Contribution("knowledge", "forward_chaining", permission.explanation))

        chance = None if now else self.tools.chance_free(spot.spot_id, start)
        if chance is not None:
            steps.append(
                Contribution(
                    "uncertainty",
                    "naive_bayes_hmm",
                    Explanation(
                        ka=f"ბაიესი და HMM: ჯავშნის გარეშე {spot.spot_code} {start:%H:%M}-ზე "
                        f"{chance:.0%} ალბათობით იქნება თავისუფალი.",
                        en=f"Bayes and HMM: without a booking, {spot.spot_code} is free at "
                        f"{start:%H:%M} with a chance of {chance:.0%}.",
                    ),
                )
            )

        price = self.tools.price(spot.spot_type, start, end)
        utility = self._booking_utility(start, percepts.now, chance, risk, loads, spot.zone_code)
        if not permission.allowed:
            utility *= 0.5
        if now:
            utility = 0.3
        title = (
            Explanation(ka=f"დაჯავშნეთ {spot.spot_code}", en=f"Book {spot.spot_code}")
            if permission.allowed
            else Explanation(ka="ჯავშანი არ დაიშვება", en="Not allowed")
        )
        explanation = Explanation(
            ka=f"{why.ka} {spot.spot_code} (სექცია {spot.zone_code}), {_ka_money(price)}.",
            en=f"{why.en} {spot.spot_code} (section {spot.zone_code}), {price} ₾.",
        )
        if not permission.allowed:
            explanation = Explanation(
                ka=f"{why.ka} {permission.explanation.ka}",
                en=f"{why.en} {permission.explanation.en}",
            )
        body = {"spot_id": spot.spot_id, "start": start.isoformat(), "end": end.isoformat()}
        return Recommendation(
            kind=Kind.PARK_NOW if now else Kind.BOOK,
            utility=round(utility, 3),
            title=title,
            explanation=explanation,
            contributions=tuple(steps),
            price=price,
            start=start,
            end=end,
            spot_id=spot.spot_id,
            spot_code=spot.spot_code,
            zone_code=spot.zone_code,
            action=Action("POST", "/api/bookings", body) if permission.allowed else None,
        )

    @staticmethod
    def _booking_utility(
        start: datetime,
        now: datetime,
        chance: float | None,
        risk: float | None,
        loads: dict[str, float] | None,
        zone: str,
    ) -> float:
        """Sooner and riskier means more useful to book now. Sooner weighs more: a driver whose
        lecture is about to start needs a spot even if one is likely free (half as useful after
        about 4 hours). The risk is the best estimate available: the chance model, else Minimax,
        else the forecast of the section."""
        hours = max(0.0, (start - now) / timedelta(hours=1))
        urgency = exp(-hours / 6)
        if chance is not None:
            danger = 1 - chance
        elif risk is not None:
            danger = risk
        elif loads is not None:
            danger = loads.get(zone, 0.5)
        else:
            danger = 0.5
        return 0.3 + 0.45 * urgency + 0.25 * min(1.0, max(0.0, danger))


def _minimax(zone: str, risk: float) -> Explanation:
    if risk >= 0.99:
        return Explanation(
            ka=f"Minimax: პიკის საათებში უარეს შემთხვევაში ყველა სექცია შეიძლება შეივსოს; "
            f"{zone} ყველაზე დიდხანს გაძლებს. ჯავშანი ადგილს დაგიცავთ.",
            en=f"Minimax: at peak hours every section can fill up in the worst case; {zone} "
            "holds out longest. A booking keeps the spot for you.",
        )
    return Explanation(
        ka=f"Minimax: პიკის საათებში ყველაზე უსაფრთხოა სექცია {zone} (უარეს შემთხვევაში "
        f"შევსების რისკი {risk:.0%}).",
        en=f"Minimax: at peak hours section {zone} is the safest (worst-case risk of finding "
        f"it full: {risk:.0%}).",
    )


def _ka_money(price: Decimal) -> str:
    """As ``formatMoney()`` writes it in Georgian."""
    return f"{price:.2f} ₾".replace(".", ",")


_KA_WEEKDAYS = ["ორშაბათი", "სამშაბათი", "ოთხშაბათი", "ხუთშაბათი", "პარასკევი", "შაბათი", "კვირა"]
_EN_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _day(day: date, today: date | None = None) -> tuple[str, str]:
    if today is not None and day == today:
        return "დღეს", "Today"
    if today is not None and day == today + timedelta(days=1):
        return "ხვალ", "Tomorrow"
    return (
        f"{_KA_WEEKDAYS[day.weekday()]}, {day.day:02d}.{day.month:02d}",
        f"{_EN_WEEKDAYS[day.weekday()]} {day.day:02d}.{day.month:02d}",
    )
