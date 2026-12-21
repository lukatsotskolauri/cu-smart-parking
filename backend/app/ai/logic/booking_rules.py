"""Who may book what and when. To change a rule, edit the table, not the booking code.

AI area: Knowledge
"""

from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from functools import cache
from typing import Any

from pydantic import BaseModel

from app.ai.logic.engine import Condition, Rule, RuleResult, evaluate, join
from app.core.errors import ErrorKey
from app.core.explanation import Explanation
from app.models import SpotType, UserRole


@dataclass(frozen=True)
class PermitFacts:
    role: UserRole
    spot_type: SpotType

    @property
    def params(self) -> dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in fields(self)}


@dataclass(frozen=True)
class BookingFacts(PermitFacts):
    now: datetime
    start: datetime
    #: Some part of the booking lies in the peak hours.
    in_peak: bool
    #: For the texts, e.g. "09:00–13:00".
    peak_hours: str
    trust_score: int
    active_bookings: int
    #: Not cancelled, starting on the same day as the new one.
    bookings_that_day: int
    max_per_day: int
    max_active: int = 1
    low_trust: int = 50
    low_trust_hours: int = 1


@dataclass(frozen=True)
class Deny:
    status: int
    key: ErrorKey
    #: Names of the facts that the message needs.
    params: tuple[str, ...] = ()


class Decision(BaseModel):
    allowed: bool
    explanation: Explanation
    rules: list[RuleResult]


PERMIT_RULES: tuple[Rule[PermitFacts, Deny], ...] = (
    Rule(
        id="disabled_spots",
        when=(
            Condition(
                Explanation(ka="ადგილი შშმ მძღოლებისთვისაა", en="the spot is for disabled drivers"),
                lambda f: f.spot_type == SpotType.DISABLED,
            ),
            Condition(
                Explanation(ka="მძღოლი არ არის შშმ პირი", en="the driver is not a disabled driver"),
                lambda f: f.role != UserRole.DISABLED,
            ),
        ),
        then=Deny(403, ErrorKey.SPOT_TYPE_NOT_ALLOWED),
        because=Explanation(
            ka="ამ ადგილის დაჯავშნა მხოლოდ შშმ მძღოლებს შეუძლიათ.",
            en="Only disabled drivers can book this spot.",
        ),
    ),
    Rule(
        id="staff_spots",
        when=(
            Condition(
                Explanation(ka="ადგილი თანამშრომლებისთვისაა", en="the spot is for staff"),
                lambda f: f.spot_type == SpotType.STAFF,
            ),
            Condition(
                Explanation(ka="მძღოლი არ არის თანამშრომელი", en="the driver is not staff"),
                lambda f: f.role != UserRole.STAFF,
            ),
        ),
        then=Deny(403, ErrorKey.SPOT_TYPE_NOT_ALLOWED),
        because=Explanation(
            ka="ამ ადგილის დაჯავშნა მხოლოდ თანამშრომლებს შეუძლიათ.",
            en="Only staff can book this spot.",
        ),
    ),
)

#: In order of importance: the first rule that fires decides the error message.
BOOKING_RULES: tuple[Rule[BookingFacts, Deny], ...] = (
    *PERMIT_RULES,
    Rule(
        id="one_active_booking",
        when=(
            Condition(
                Explanation(
                    ka="აქტიური ჯავშნები: {active_bookings} (მაქსიმუმ {max_active})",
                    en="active bookings: {active_bookings} (at most {max_active})",
                ),
                lambda f: f.active_bookings >= f.max_active,
            ),
        ),
        then=Deny(409, ErrorKey.ACTIVE_BOOKING_EXISTS),
        because=Explanation(
            ka="ერთდროულად მხოლოდ {max_active} აქტიური ჯავშანი შეიძლება გქონდეთ.",
            en="You can have only {max_active} active booking at a time.",
        ),
    ),
    Rule(
        id="daily_limit",
        when=(
            Condition(
                Explanation(
                    ka="ჯავშნები ამ დღეს: {bookings_that_day} (მაქსიმუმ {max_per_day})",
                    en="bookings on that day: {bookings_that_day} (at most {max_per_day})",
                ),
                lambda f: f.bookings_that_day >= f.max_per_day,
            ),
        ),
        then=Deny(409, ErrorKey.DAILY_LIMIT, ("max_per_day",)),
        because=Explanation(
            ka="ერთ დღეს მაქსიმუმ {max_per_day} ჯავშანია შესაძლებელი.",
            en="At most {max_per_day} bookings per day are possible.",
        ),
    ),
    Rule(
        id="low_trust_in_peak_hours",
        when=(
            Condition(
                Explanation(
                    ka="სანდოობის ქულა {trust_score} ნაკლებია {low_trust}-ზე",
                    en="the trust score {trust_score} is below {low_trust}",
                ),
                lambda f: f.trust_score < f.low_trust,
            ),
            Condition(
                Explanation(
                    ka="ჯავშანი პიკის საათებშია ({peak_hours}, სამუშაო დღეები)",
                    en="the booking is in peak hours ({peak_hours}, workdays)",
                ),
                lambda f: f.in_peak,
            ),
            Condition(
                Explanation(
                    ka="დაწყებამდე {low_trust_hours} საათზე მეტია",
                    en="it starts more than {low_trust_hours} hour from now",
                ),
                lambda f: f.start - f.now > timedelta(hours=f.low_trust_hours),
            ),
        ),
        then=Deny(403, ErrorKey.LOW_TRUST_IN_PEAK, ("low_trust", "low_trust_hours")),
        because=Explanation(
            ka="როცა სანდოობის ქულა {low_trust}-ზე ნაკლებია, პიკის საათებში ადგილის დაჯავშნა "
            "მაქსიმუმ {low_trust_hours} საათით ადრე შეიძლება.",
            en="With a trust score below {low_trust}, spots in peak hours can be booked at most "
            "{low_trust_hours} hour ahead.",
        ),
    ),
)

ALLOWED = Explanation(
    ka="დაჯავშნა დაშვებულია: არც ერთი ამკრძალავი წესი არ ამოქმედდა.",
    en="The booking is allowed: no rule forbids it.",
)


def decide_booking(facts: BookingFacts) -> tuple[Decision, Deny | None]:
    """The decision, and the most important reason if it is a refusal."""
    fired, results = evaluate(BOOKING_RULES, facts)
    reasons = [r.explanation for r in results if r.fired]
    decision = Decision(
        allowed=not fired, explanation=join(reasons) if reasons else ALLOWED, rules=results
    )
    return decision, fired[0].then if fired else None


@cache
def allowed_spot_types(role: UserRole) -> frozenset[SpotType]:
    """What the permit rules leave open. EV spots are open to everyone for now, because we do
    not know which users drive an electric car."""
    return frozenset(t for t in SpotType if not evaluate(PERMIT_RULES, PermitFacts(role, t))[0])
