"""The language of the knowledge base: atoms, literals and rules, and how they are written.

    ¬VIPMember(user)          a literal: a predicate with its terms, or the opposite of one
    score < low_trust         a comparison; it is true or false as soon as the values are known
    MaxAdvance(user, 1h)      terms are names, numbers and durations (3h, 30min)

In a rule a name is an object (``user``), a parameter of the knowledge base (``low_trust``) or a
variable (``score``). Grounding puts the values in; the atoms that remain are the propositions of
the inference engines.

AI area: Knowledge
"""

import operator
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from typing import NamedTuple

UNITS = {"h": timedelta(hours=1), "min": timedelta(minutes=1), "s": timedelta(seconds=1)}
COMPARE = {"<": operator.lt, "≤": operator.le, ">": operator.gt, "≥": operator.ge}
OPPOSITE = {"<": "≥", "≥": "<", ">": "≤", "≤": ">"}


class Name(str):
    """A term of a rule whose value is not known yet."""

    __slots__ = ()


Value = str | int | timedelta


class Atom(NamedTuple):
    predicate: str
    args: tuple[Value, ...]

    @property
    def is_comparison(self) -> bool:
        return self.predicate in COMPARE

    @property
    def names(self) -> list[Name]:
        return [arg for arg in self.args if isinstance(arg, Name)]

    def compare(self) -> bool:
        left, right = self.args
        return COMPARE[self.predicate](left, right)

    def bind(self, values: Mapping[str, Value]) -> "Atom":
        return Atom(
            self.predicate,
            tuple(values.get(a, a) if isinstance(a, Name) else a for a in self.args),
        )

    def __str__(self) -> str:
        args = [show(a) for a in self.args]
        if self.is_comparison:
            return f"{args[0]} {self.predicate} {args[1]}"
        return f"{self.predicate}({', '.join(args)})"


class Literal(NamedTuple):
    atom: Atom
    positive: bool = True

    @property
    def opposite(self) -> "Literal":
        return Literal(self.atom, not self.positive)

    def bind(self, values: Mapping[str, Value]) -> "Literal":
        return Literal(self.atom.bind(values), self.positive)

    def __str__(self) -> str:
        if self.positive:
            return str(self.atom)
        if self.atom.is_comparison:
            return str(self.atom._replace(predicate=OPPOSITE[self.atom.predicate]))
        return f"¬{self.atom}"


@dataclass(frozen=True)
class Parameter:
    """A named value of the knowledge base. The unit counts in formulas, not in texts."""

    value: str | int
    unit: str | None = None

    @property
    def term(self) -> Value:
        return self.value * UNITS[self.unit] if self.unit else self.value


def show(value: Value, units: Mapping[str, str] | None = None) -> str:
    """``units`` holds the words for h, min and s in another language than that of formulas."""
    if not isinstance(value, timedelta):
        return str(value)
    seconds = round(abs(value).total_seconds())
    parts = zip(UNITS, (seconds // 3600, seconds // 60 % 60, seconds % 60), strict=True)
    if units:
        text = " ".join(f"{n} {units[unit]}" for unit, n in parts if n) or f"0 {units['min']}"
    else:
        text = " ".join(f"{n}{unit}" for unit, n in parts if n) or "0min"
    return f"-{text}" if value < timedelta(0) and seconds else text


_ATOM = re.compile(r"([A-Z]\w*)\(([^()]*)\)")
_COMPARISON = re.compile(r"(\S+)\s*(<=|>=|[<>≤≥])\s*(\S+)")
_DURATION = re.compile(r"(\d+)(h|min|s)")


def _parse_term(text: str) -> Value:
    text = text.strip()
    if text.isdecimal():
        return int(text)
    if match := _DURATION.fullmatch(text):
        return int(match[1]) * UNITS[match[2]]
    if re.fullmatch(r"[a-z]\w*", text):
        return Name(text)
    raise ValueError(f"not a term: {text!r}")


def parse_literal(text: str) -> Literal:
    text = text.strip()
    positive = not text.startswith(("¬", "!"))
    body = text if positive else text[1:].strip()
    if match := _ATOM.fullmatch(body):
        return Literal(Atom(match[1], tuple(_parse_term(t) for t in match[2].split(","))), positive)
    if positive and (match := _COMPARISON.fullmatch(body)):
        sign = {"<=": "≤", ">=": "≥"}.get(match[2], match[2])
        return Literal(Atom(sign, (_parse_term(match[1]), _parse_term(match[3]))))
    raise ValueError(f"not a formula: {text!r}")


@dataclass(frozen=True)
class GroundRule:
    """premises → conclusion, with all values filled in."""

    id: str
    premises: tuple[Literal, ...]
    conclusion: Literal
    #: The values of the names in the rule.
    values: Mapping[str, Value]

    def __str__(self) -> str:
        return implication(self.premises, self.conclusion)


def implication(premises: Iterable[Literal], conclusion: Literal) -> str:
    return f"{' ∧ '.join(map(str, premises))} → {conclusion}"
