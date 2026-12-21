"""How the behaviour of a driver changes their trust score.

AI area: Knowledge
"""

from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from typing import Any

from app.ai.logic.engine import Condition, Rule, evaluate
from app.core.explanation import Explanation
from app.models import EventType

MIN_TRUST, MAX_TRUST = 0, 150
FREE_CANCEL_MINUTES = 30


@dataclass(frozen=True)
class TrustFacts:
    event: EventType
    at: datetime
    #: Planned start of the booking.
    start: datetime
    created_at: datetime
    grace_minutes: int
    free_cancel_minutes: int = FREE_CANCEL_MINUTES

    @property
    def params(self) -> dict[str, Any]:
        return {f.name: getattr(self, f.name) for f in fields(self)}


def _happened(event: EventType, ka: str, en: str) -> Condition[TrustFacts]:
    return Condition(Explanation(ka=ka, en=en), lambda f: f.event == event)


def _is_early_cancel(f: TrustFacts) -> bool:
    return f.start - f.at >= timedelta(minutes=f.free_cancel_minutes)


def _is_on_time(f: TrustFacts) -> bool:
    # A booking made for "right now" cannot be answered before it exists.
    return f.at <= max(f.start, f.created_at) + timedelta(minutes=f.grace_minutes)


_NO_SHOW = _happened(EventType.NO_SHOW, "მძღოლი არ მოვიდა", "the driver did not come")
_CANCELLED = _happened(EventType.CANCEL, "ჯავშანი გაუქმდა", "the booking was cancelled")
_CHECKED_IN = _happened(EventType.ENTER, "მძღოლმა მოსვლა დაადასტურა", "the driver checked in")

#: The effect is the change of the score in points.
TRUST_RULES: tuple[Rule[TrustFacts, int], ...] = (
    Rule(
        id="no_show",
        when=(_NO_SHOW,),
        then=-10,
        because=Explanation(ka="დაჯავშნა, მაგრამ არ მოვიდა", en="Booked but did not come"),
    ),
    Rule(
        id="early_cancel",
        when=(
            _CANCELLED,
            Condition(
                Explanation(
                    ka="დაწყებამდე სულ მცირე {free_cancel_minutes} წუთით ადრე",
                    en="at least {free_cancel_minutes} minutes before the start",
                ),
                _is_early_cancel,
            ),
        ),
        then=0,
        because=Explanation(
            ka="გაუქმება დაწყებამდე სულ მცირე {free_cancel_minutes} წუთით ადრე",
            en="Cancelled at least {free_cancel_minutes} minutes before the start",
        ),
    ),
    Rule(
        id="late_cancel",
        when=(
            _CANCELLED,
            Condition(
                Explanation(
                    ka="დაწყებამდე {free_cancel_minutes} წუთზე ნაკლებით ადრე",
                    en="less than {free_cancel_minutes} minutes before the start",
                ),
                lambda f: not _is_early_cancel(f),
            ),
        ),
        #: Half of a no-show, so giving up a spot late is still better than not coming.
        then=-5,
        because=Explanation(
            ka="გაუქმება დაწყებამდე {free_cancel_minutes} წუთზე ნაკლებით ადრე",
            en="Cancelled less than {free_cancel_minutes} minutes before the start",
        ),
    ),
    Rule(
        id="check_in_on_time",
        when=(
            _CHECKED_IN,
            Condition(
                Explanation(
                    ka="დაწყებიდან არაუგვიანეს {grace_minutes} წუთისა",
                    en="no later than {grace_minutes} minutes after the start",
                ),
                _is_on_time,
            ),
        ),
        then=2,
        because=Explanation(ka="დროულად მოვიდა", en="Checked in on time"),
    ),
)


def new_trust_score(score: int, facts: TrustFacts) -> int:
    fired, _ = evaluate(TRUST_RULES, facts)
    return min(MAX_TRUST, max(MIN_TRUST, score + sum(rule.then for rule in fired)))
