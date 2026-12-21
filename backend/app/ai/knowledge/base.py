"""The knowledge base: rules, parameters and the words for facts, read from a file.

The file is only data, so it can be edited without touching the program. ``KnowledgeBase``
refuses rules that make no sense before they judge anybody.

AI area: Knowledge
"""

import typing
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from graphlib import CycleError, TopologicalSorter
from itertools import product
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, PlainSerializer, model_validator

from app.ai.knowledge.language import (
    Atom,
    GroundRule,
    Literal,
    Name,
    Parameter,
    Value,
    implication,
    parse_literal,
    show,
)
from app.core.errors import ErrorKey
from app.core.explanation import Explanation

Topic = typing.Literal["booking", "trust"]
#: Kinds of objects. In a rule these names stand for every object of that kind.
SORTS = ("user", "spot", "time", "booking")
#: Words for the units of a duration in a text.
UNIT_WORDS = {
    "ka": {"h": "სთ", "min": "წთ", "s": "წმ"},
    "en": {"h": "h", "min": "min", "s": "s"},
}

Formula = Annotated[
    Any,
    BeforeValidator(lambda v: parse_literal(v) if isinstance(v, str) else v),
    PlainSerializer(str),
]


# --- the file ---


class _Data(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Premise(_Data):
    formula: Formula
    #: Comparisons are told by the rule, all others by the vocabulary.
    text: Explanation | None = None
    #: Said when the comparison does not hold.
    otherwise: Explanation | None = None

    @model_validator(mode="before")
    @classmethod
    def _short_form(cls, data: Any) -> Any:
        return {"formula": data} if isinstance(data, str) else data


class Refusal(_Data):
    """What the API answers if this rule forbids a booking."""

    status: int = Field(ge=400, le=499)
    key: ErrorKey
    #: Parameters that the message needs.
    params: tuple[str, ...] = ()


class Rule(_Data):
    id: str
    topic: Topic
    premises: tuple[Premise, ...] = Field(alias="if", min_length=1)
    conclusion: Formula = Field(alias="then")
    #: Said when the rule fires.
    text: Explanation
    error: Refusal | None = None

    @property
    def formula(self) -> str:
        return implication([p.formula for p in self.premises], self.conclusion)


class Words(_Data):
    """How to say that a predicate holds or not. {1} is its second term."""

    holds: Explanation
    fails: Explanation
    #: A measured number: always known, so it is not a condition by itself.
    is_measure: bool = False


class ParameterData(_Data):
    value: int
    unit: typing.Literal["h", "min", "s"] | None = None


class KnowledgeFile(_Data):
    parameters: dict[str, ParameterData]
    #: Parameters that belong to the settings of the app; it gives them with the facts.
    given: tuple[str, ...]
    vocabulary: dict[str, Words]
    #: In order of importance: the first rule that forbids a booking decides the error message.
    rules: tuple[Rule, ...]


# --- the knowledge base ---


@dataclass(frozen=True)
class Situation:
    """What is known about one question."""

    topic: Topic
    facts: Mapping[Atom, bool]
    given: Mapping[str, Parameter] = field(default_factory=dict)
    #: Objects by kind. If there is one of each, the kinds serve as their names.
    objects: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: {sort: (sort,) for sort in SORTS}
    )


class KnowledgeBase:
    def __init__(self, data: KnowledgeFile) -> None:
        self.vocabulary = data.vocabulary
        self.rules = {rule.id: rule for rule in data.rules}
        self.parameters = {n: Parameter(p.value, p.unit) for n, p in data.parameters.items()}
        _check(data)
        self._terms = {name: p.term for name, p in self.parameters.items()}
        self._position = {rule.id: n for n, rule in enumerate(data.rules)}
        #: By topic, with the premises and the kinds of objects in them; rules that conclude
        #: something come before those that use it.
        self._ordered: dict[str, list[tuple[Rule, list[Literal], list[str]]]] = {}
        for rule in _sorted_by_use(data.rules):
            premises = [p.formula for p in rule.premises]
            used = {name for f in (*premises, rule.conclusion) for name in f.atom.names}
            sorts = [sort for sort in SORTS if sort in used]
            self._ordered.setdefault(rule.topic, []).append((rule, premises, sorts))

    @classmethod
    def load(cls, path: Path) -> "KnowledgeBase":
        return cls(KnowledgeFile.model_validate_json(path.read_text(encoding="utf-8")))

    def ground(self, situation: Situation) -> list[GroundRule]:
        """Every rule of the topic with all values that could matter, in the order of the file.

        Whether the facts are true plays no role here: that is the job of the inference.
        """
        candidates: dict[str, list[Atom]] = {}
        for atom in situation.facts:
            candidates.setdefault(atom.predicate, []).append(atom)
        terms = {**self._terms, **{name: p.term for name, p in situation.given.items()}}
        found: list[GroundRule] = []
        for rule, premises, sorts in self._ordered.get(situation.topic, []):
            for objects in product(*(situation.objects.get(sort, ()) for sort in sorts)):
                start = {**terms, **dict(zip(sorts, objects, strict=True))}
                for values in _match(premises, start, candidates):
                    conclusion = rule.conclusion.bind(values)
                    found.append(
                        GroundRule(
                            rule.id, tuple(p.bind(values) for p in premises), conclusion, values
                        )
                    )
                    atoms = candidates.setdefault(conclusion.atom.predicate, [])
                    if conclusion.atom not in atoms:
                        atoms.append(conclusion.atom)
        return sorted(found, key=lambda ground: self._position[ground.id])

    def say(
        self,
        text: Explanation,
        given: Mapping[str, Parameter],
        values: Mapping[str, Value] | None = None,
        args: Sequence[Value] = (),
    ) -> Explanation:
        """Fill the {placeholders}. Parameters appear without their unit."""
        plain = {name: str(p.value) for name, p in {**self.parameters, **given}.items()}

        def fill(template: str, units: Mapping[str, str]) -> str:
            shown = {name: show(value, units) for name, value in (values or {}).items()}
            return template.format(*(show(a, units) for a in args), **{**shown, **plain})

        return Explanation(ka=fill(text.ka, UNIT_WORDS["ka"]), en=fill(text.en, UNIT_WORDS["en"]))


def _match(
    premises: list[Literal], values: dict[str, Value], candidates: Mapping[str, Iterable[Atom]]
) -> Iterator[dict[str, Value]]:
    """All ways to give the variables a value so that every positive premise is a known atom."""
    if not premises:
        yield values
        return
    (pattern, positive), *rest = premises
    atom = pattern.bind(values)
    if atom.is_comparison or not positive:
        yield from _match(rest, values, candidates)
        return
    for candidate in tuple(candidates.get(atom.predicate, ())):
        if len(candidate.args) != len(atom.args):
            continue
        bound = dict(values)
        if all(
            bound.setdefault(want, have) == have if isinstance(want, Name) else want == have
            for want, have in zip(atom.args, candidate.args, strict=True)
        ):
            yield from _match(rest, bound, candidates)


# --- validation ---


def _check(data: KnowledgeFile) -> None:
    if len({rule.id for rule in data.rules}) != len(data.rules):
        raise ValueError("two rules have the same id")
    parameters = {*data.parameters, *data.given}
    #: Whether the rules conclude a predicate or its opposite.
    signs: dict[str, bool] = {}
    for rule in data.rules:
        atom, positive = rule.conclusion
        if atom.is_comparison:
            raise ValueError(f"rule {rule.id}: a comparison cannot be a conclusion")
        if signs.setdefault(atom.predicate, positive) != positive:
            raise ValueError(f"rule {rule.id}: another rule concludes the opposite")
        if rule.error and not {*rule.error.params} <= parameters:
            raise ValueError(f"rule {rule.id}: unknown parameter in the error")

    for rule in data.rules:
        known = {*SORTS, *parameters}
        for premise in rule.premises:
            atom, positive = premise.formula
            if atom.is_comparison and not (premise.text and premise.otherwise):
                raise ValueError(f"rule {rule.id}: {atom} needs two texts")
            # "No rule has concluded it yet" is not the same as "it is false".
            if signs.get(atom.predicate, positive) != positive:
                raise ValueError(f"rule {rule.id}: uses the opposite of a conclusion")
            if positive and not atom.is_comparison:
                known.update(atom.names)
            _check_atom(rule, atom, known, data.vocabulary)
        _check_atom(rule, rule.conclusion.atom, known, data.vocabulary)


def _check_atom(rule: Rule, atom: Atom, known: set[str], vocabulary: Mapping[str, Words]) -> None:
    if not atom.is_comparison and atom.predicate not in vocabulary:
        raise ValueError(f"rule {rule.id}: no words for {atom.predicate}")
    for name in atom.names:
        if name not in known:
            raise ValueError(f"rule {rule.id}: {name} in {atom} has no value")


def _sorted_by_use(rules: Sequence[Rule]) -> list[Rule]:
    concluding: dict[str, list[str]] = {}
    for rule in rules:
        concluding.setdefault(rule.conclusion.atom.predicate, []).append(rule.id)
    needs = {
        rule.id: [
            other
            for premise in rule.premises
            for other in concluding.get(premise.formula.atom.predicate, [])
        ]
        for rule in rules
    }
    by_id = {rule.id: rule for rule in rules}
    try:
        return [by_id[rule_id] for rule_id in TopologicalSorter(needs).static_order()]
    except CycleError as exc:
        raise ValueError(f"these rules depend on each other: {exc.args[1]}") from exc
