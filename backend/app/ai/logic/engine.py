"""A small production system: IF all conditions hold THEN the effect applies.

The engine knows nothing about parking. Facts are any object with a ``params`` dict, whose
values fill the ``{placeholders}`` in the texts of conditions and rules.

AI area: Knowledge
"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Generic, Protocol, TypeVar

from pydantic import BaseModel, Field

from app.core.explanation import Explanation


class Facts(Protocol):
    @property
    def params(self) -> dict[str, Any]: ...


F = TypeVar("F", bound=Facts)
E = TypeVar("E")


@dataclass(frozen=True)
class Condition(Generic[F]):
    text: Explanation
    holds: Callable[[F], bool]


@dataclass(frozen=True)
class Rule(Generic[F, E]):
    id: str
    when: tuple[Condition[F], ...]
    then: E
    #: Said when the rule fires.
    because: Explanation


class ConditionResult(BaseModel):
    text: Explanation
    holds: bool


class RuleResult(BaseModel):
    id: str
    fired: bool = Field(description="All conditions hold")
    conditions: list[ConditionResult]
    explanation: Explanation = Field(description="What the rule says when it fires")


def fill(text: Explanation, facts: Facts) -> Explanation:
    return Explanation(ka=text.ka.format(**facts.params), en=text.en.format(**facts.params))


def join(texts: Iterable[Explanation]) -> Explanation:
    texts = list(texts)
    return Explanation(ka=" ".join(t.ka for t in texts), en=" ".join(t.en for t in texts))


def evaluate(rules: Iterable[Rule[F, E]], facts: F) -> tuple[list[Rule[F, E]], list[RuleResult]]:
    """The rules that fired, and how every rule was judged; both in the order of the rules."""
    fired, results = [], []
    for rule in rules:
        conditions = [
            ConditionResult(text=fill(c.text, facts), holds=c.holds(facts)) for c in rule.when
        ]
        fires = all(c.holds for c in conditions)
        if fires:
            fired.append(rule)
        results.append(
            RuleResult(
                id=rule.id,
                fired=fires,
                conditions=conditions,
                explanation=fill(rule.because, facts),
            )
        )
    return fired, results
