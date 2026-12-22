"""Questions about parking, answered with the knowledge base in ``rules.json``.

AI area: Knowledge
"""

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.ai.knowledge.base import KnowledgeBase, KnowledgeFile, Situation
from app.ai.knowledge.inference import ModelCheck, check_models, forward_chain
from app.ai.knowledge.language import Atom, GroundRule, Parameter
from app.ai.knowledge.proof import Inference, Proof, RuleResult
from app.core.errors import ErrorKey
from app.core.explanation import Explanation
from app.models import EventType, SpotType, UserRole

RULES_FILE = Path(__file__).with_name("rules.json")
CAN_BOOK = Atom("CanBook", ("user", "spot"))
MIN_TRUST, MAX_TRUST = 0, 150

ALLOWED = Explanation(
    ka="დაჯავშნა დაშვებულია: არც ერთი ამკრძალავი წესი არ ამოქმედდა.",
    en="The booking is allowed: no rule forbids it.",
)


@dataclass(frozen=True)
class KnowledgeChanges:
    """What an admin changed in the rules file while the app runs; the file stays as it is."""

    #: Parameter name -> new value, e.g. ``low_trust`` -> 40.
    parameters: dict[str, int] = field(default_factory=dict)
    #: Trust rule id -> how many points its penalty or reward is.
    points: dict[str, int] = field(default_factory=dict)
    #: Rules that no longer take part in any inference.
    disabled: frozenset[str] = frozenset()


_changes = KnowledgeChanges()


def build_knowledge_base(changes: KnowledgeChanges) -> KnowledgeBase:
    """The rules file with these changes. Raises ValueError if they do not fit it."""
    data = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    for name, value in changes.parameters.items():
        if name not in data["parameters"]:
            raise ValueError(f"unknown parameter {name}")
        data["parameters"][name]["value"] = value
    known = {rule["id"]: rule for rule in data["rules"]}
    for rule_id, amount in changes.points.items():
        rule = known.get(rule_id)
        predicate = rule and rule["then"].split("(")[0]
        if predicate not in ("Penalty", "Reward") or amount < 0:
            raise ValueError(f"rule {rule_id} has no points to change")
        rule["then"] = f"{predicate}(user, {amount})"
    if not changes.disabled <= known.keys():
        raise ValueError("unknown rule")
    data["rules"] = [rule for rule in data["rules"] if rule["id"] not in changes.disabled]
    kb = KnowledgeBase(KnowledgeFile.model_validate(data))
    for rule in kb.rules.values():
        if (rule.conclusion.atom.predicate == CAN_BOOK.predicate) != (rule.error is not None):
            raise ValueError(f"rule {rule.id}: an error belongs to rules that forbid a booking")
    return kb


@cache
def knowledge_base() -> KnowledgeBase:
    return build_knowledge_base(_changes)


def original_knowledge_base() -> KnowledgeBase:
    """As the file says, for the defaults that the admin page shows."""
    return build_knowledge_base(KnowledgeChanges())


def change_knowledge_base(changes: KnowledgeChanges) -> KnowledgeBase:
    """From now on every inference uses the rules with these changes."""
    global _changes  # noqa: PLW0603 - one knowledge base for the whole app
    kb = build_knowledge_base(changes)
    _changes = changes
    knowledge_base.cache_clear()
    return kb


def knowledge_changes() -> KnowledgeChanges:
    return _changes


# --- may this booking be made? ---


def permit_facts(
    role: UserRole, spot_type: SpotType, is_vip_member: bool = False, prepaid: bool = False
) -> dict[Atom, bool]:
    return {
        Atom("Staff", ("user",)): role == UserRole.STAFF,
        Atom("DisabledDriver", ("user",)): role == UserRole.DISABLED,
        Atom("VIPMember", ("user",)): is_vip_member,
        Atom("Prepaid", ("booking",)): prepaid,
        Atom("StaffSpot", ("spot",)): spot_type == SpotType.STAFF,
        Atom("DisabledSpot", ("spot",)): spot_type == SpotType.DISABLED,
        Atom("VIP", ("spot",)): spot_type == SpotType.VIP,
    }


@dataclass(frozen=True)
class BookingFacts:
    role: UserRole
    spot_type: SpotType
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
    is_vip_member: bool = False
    #: The driver pays the estimated cost when booking (simulated payment).
    prepaid: bool = False

    @property
    def situation(self) -> Situation:
        ahead = max(self.start - self.now, timedelta(0))
        return Situation(
            topic="booking",
            facts={
                **permit_facts(self.role, self.spot_type, self.is_vip_member, self.prepaid),
                Atom("TrustScore", ("user", self.trust_score)): True,
                Atom("ActiveBookings", ("user", self.active_bookings)): True,
                Atom("BookingsThatDay", ("user", self.bookings_that_day)): True,
                Atom("Peak", ("time",)): self.in_peak,
                Atom("Advance", ("time", ahead)): True,
            },
            given={
                "max_per_day": Parameter(self.max_per_day),
                "peak_hours": Parameter(self.peak_hours),
            },
        )


@dataclass(frozen=True)
class Refused:
    """What the API answers."""

    status: int
    key: ErrorKey
    params: dict[str, Any] = field(default_factory=dict)


class Decision(BaseModel):
    allowed: bool
    explanation: Explanation
    rules: list[RuleResult]
    proof: Proof


def decide_booking(facts: BookingFacts) -> tuple[Decision, Refused | None]:
    """The decision, and the most important reason if it is a refusal."""
    return _decide(Inference(knowledge_base(), facts.situation))


def ask_can_book(facts: BookingFacts) -> tuple[Decision, Inference, ModelCheck]:
    """The same question for both engines: forward chaining decides, model checking confirms."""
    inference = Inference(knowledge_base(), facts.situation)
    check = check_models(inference.situation.facts, inference.rules, CAN_BOOK)
    return _decide(inference)[0], inference, check


def _decide(inference: Inference) -> tuple[Decision, Refused | None]:
    forbidding = [rule for rule in inference.rules if rule.conclusion.atom == CAN_BOOK]
    results = [inference.judge(rule) for rule in forbidding]
    reasons = [r for r in results if r.fired]
    decision = Decision(
        allowed=inference.chain.is_true(CAN_BOOK),
        explanation=ALLOWED if not reasons else _join([r.explanation for r in reasons]),
        rules=results,
        proof=inference.prove(CAN_BOOK),
    )
    if not reasons:
        return decision, None
    kb = inference.kb
    error = kb.rules[reasons[0].id].error
    parameters = {**kb.parameters, **inference.situation.given}
    params = {name: parameters[name].value for name in error.params}
    return decision, Refused(error.status, error.key, params)


def _join(texts: list[Explanation]) -> Explanation:
    return Explanation(ka=" ".join(t.ka for t in texts), en=" ".join(t.en for t in texts))


@cache
def allowed_spot_types(
    role: UserRole, is_vip_member: bool = False, prepaid: bool = False
) -> frozenset[SpotType]:
    """What the rules about spot types leave open, without paying in advance or with it. EV spots
    are open to everyone for now, because we do not know which users drive an electric car."""

    def is_open(spot_type: SpotType) -> bool:
        # Without facts about bookings and the time, only the rules about types can apply.
        facts = permit_facts(role, spot_type, is_vip_member, prepaid)
        rules = knowledge_base().ground(Situation(topic="booking", facts=facts))
        return forward_chain(facts, rules).is_true(CAN_BOOK)

    return frozenset(t for t in SpotType if is_open(t))


# --- how does the trust score change? ---


@dataclass(frozen=True)
class TrustFacts:
    event: EventType
    at: datetime
    #: Planned start of the booking.
    start: datetime
    created_at: datetime
    grace_minutes: int

    @property
    def situation(self) -> Situation:
        # A booking made for "right now" cannot be answered before it exists.
        expected = max(self.start, self.created_at)
        return Situation(
            topic="trust",
            facts={
                Atom("NoShow", ("booking",)): self.event == EventType.NO_SHOW,
                Atom("Cancelled", ("booking",)): self.event == EventType.CANCEL,
                Atom("CheckedIn", ("booking",)): self.event == EventType.ENTER,
                Atom("Notice", ("booking", self.start - self.at)): True,
                Atom("Delay", ("booking", self.at - expected)): True,
            },
            given={"grace_minutes": Parameter(self.grace_minutes, "min")},
        )


def points(conclusion: Atom) -> int:
    """Penalty(user, 10) is -10 points, Reward(user, 2) is +2."""
    amount = conclusion.args[1]
    return -amount if conclusion.predicate == "Penalty" else amount


def _fired_trust_rules(facts: TrustFacts) -> tuple[GroundRule, ...]:
    situation = facts.situation
    return forward_chain(situation.facts, knowledge_base().ground(situation)).fired


def new_trust_score(score: int, facts: TrustFacts) -> int:
    change = sum(points(rule.conclusion.atom) for rule in _fired_trust_rules(facts))
    return min(MAX_TRUST, max(MIN_TRUST, score + change))


def prove_trust_change(facts: TrustFacts) -> list[Proof]:
    """Why the score changes; empty if no rule is about this behaviour."""
    inference = Inference(knowledge_base(), facts.situation)
    return [inference.prove(rule.conclusion.atom) for rule in inference.chain.fired]
