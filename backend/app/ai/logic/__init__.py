"""The names of the step 6 rules engine, now answered by ``app.ai.knowledge``.

New code imports from there. This module only keeps the old interface, so that the tests of step 6
run unchanged against the knowledge base. ``BOOKING_RULES`` are the five rules of that step; the
rules added since then have their cases in ``tests/test_knowledge.py``.

AI area: Knowledge
"""

from collections.abc import Sequence

from app.ai.knowledge import (
    BookingFacts,
    Inference,
    RuleResult,
    TrustFacts,
    allowed_spot_types,
    decide_booking,
    knowledge_base,
    new_trust_score,
)
from app.ai.knowledge.base import Rule

_ADDED_SINCE = {"vip_spots"}
_RULES = knowledge_base().rules.values()

#: The rules that forbid a booking, without those that only prepare a conclusion.
BOOKING_RULES = tuple(r for r in _RULES if r.error and r.id not in _ADDED_SINCE)
TRUST_RULES = tuple(r for r in _RULES if r.topic == "trust")


def evaluate(
    rules: Sequence[Rule], facts: BookingFacts | TrustFacts
) -> tuple[list[Rule], list[RuleResult]]:
    """The rules that fired, and how every rule was judged; both in the order of the rules."""
    inference = Inference(knowledge_base(), facts.situation)
    results = {ground.id: inference.judge(ground) for ground in inference.rules}
    return [r for r in rules if results[r.id].fired], [results[r.id] for r in rules]


__all__ = [
    "BOOKING_RULES",
    "TRUST_RULES",
    "BookingFacts",
    "TrustFacts",
    "allowed_spot_types",
    "decide_booking",
    "evaluate",
    "new_trust_score",
]
