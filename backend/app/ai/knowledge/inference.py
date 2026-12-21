"""Two inference engines over the same propositions, both written from scratch.

``forward_chain``  data-driven: fires every rule whose premises are known, until nothing is new
``check_models``   goes through the possible worlds and looks at those where everything known is
                   true: a statement follows if it is true in all of them

They have to agree. That needs the closed-world assumption for conclusions: nothing is concluded
without a rule. Forward chaining gets it for free. For model checking it is written down: what a
rule can conclude is true *only if* the premises of one of its rules hold (Clark's completion).

AI area: Knowledge
"""

from collections import defaultdict, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from app.ai.knowledge.language import Atom, GroundRule, Literal


def basic_facts(facts: Mapping[Atom, bool], rules: Sequence[GroundRule]) -> dict[Atom, bool]:
    """The facts and the results of the comparisons; anything else that a rule asks for is false."""
    concluded = {rule.conclusion.atom for rule in rules}
    basic = {atom: value for atom, value in facts.items() if atom not in concluded}
    for rule in rules:
        for atom, _ in rule.premises:
            if atom not in basic and atom not in concluded:
                basic[atom] = atom.compare() if atom.is_comparison else False
    return basic


# --- forward chaining ---


@dataclass(frozen=True)
class Chain:
    #: In the order in which they fired.
    fired: tuple[GroundRule, ...]
    known: frozenset[Literal]
    #: Atoms that rules conclude, and whether they conclude the atom or its opposite.
    concludes: Mapping[Atom, bool]

    def is_true(self, atom: Atom) -> bool:
        """What was never concluded is the opposite of what the rules conclude."""
        if atom in self.concludes:
            sign = self.concludes[atom]
            return sign if Literal(atom, sign) in self.known else not sign
        return Literal(atom) in self.known

    def holds(self, literal: Literal) -> bool:
        return self.is_true(literal.atom) is literal.positive


def forward_chain(facts: Mapping[Atom, bool], rules: Sequence[GroundRule]) -> Chain:
    """Linear in the size of the rules: every rule keeps the premises that are still open."""
    open_premises = [set(rule.premises) for rule in rules]
    waiting: dict[Literal, list[int]] = defaultdict(list)
    for index, premises in enumerate(open_premises):
        for literal in premises:
            waiting[literal].append(index)
    agenda = deque(Literal(atom, value) for atom, value in basic_facts(facts, rules).items())
    known = set(agenda)
    fired = []
    while agenda:
        literal = agenda.popleft()
        for index in waiting.get(literal, ()):
            open_premises[index].discard(literal)
            if open_premises[index]:
                continue
            rule = rules[index]
            fired.append(rule)
            if rule.conclusion not in known:
                known.add(rule.conclusion)
                agenda.append(rule.conclusion)
    return Chain(
        fired=tuple(fired),
        known=frozenset(known),
        concludes={rule.conclusion.atom: rule.conclusion.positive for rule in rules},
    )


# --- model checking ---

#: Which propositions are true; those that were not tried yet are missing.
World = Mapping[Atom, bool]


@dataclass(frozen=True)
class ModelCheck:
    #: True or False if that follows, None if it is open (or no world fits).
    answer: bool | None
    propositions: int
    #: Assignments of true and false that were tried, complete or not.
    visited: int
    #: Worlds in which everything known is true.
    models: int


def _all_hold(literals: Iterable[Literal], world: World) -> bool | None:
    """None: depends on propositions without a value."""
    result: bool | None = True
    for atom, positive in literals:
        value = world.get(atom)
        if value is None:
            result = None
        elif value is not positive:
            return False
    return result


@dataclass(frozen=True)
class _Implication:
    """If all premises hold, the conclusion holds. A fact has no premises."""

    premises: tuple[Literal, ...]
    conclusion: Literal

    def literals(self) -> Iterable[Literal]:
        return (*self.premises, self.conclusion)

    def is_broken(self, world: World) -> bool:
        return (
            _all_hold([self.conclusion], world) is False and _all_hold(self.premises, world) is True
        )


@dataclass(frozen=True)
class _OnlyIf:
    """The conclusion holds only if one of the reasons does."""

    conclusion: Literal
    reasons: tuple[tuple[Literal, ...], ...]

    def literals(self) -> Iterable[Literal]:
        return (self.conclusion, *(p for reason in self.reasons for p in reason))

    def is_broken(self, world: World) -> bool:
        return _all_hold([self.conclusion], world) is True and all(
            _all_hold(reason, world) is False for reason in self.reasons
        )


def check_models(
    facts: Mapping[Atom, bool], rules: Sequence[GroundRule], query: Atom
) -> ModelCheck:
    """Try true and false for one proposition after the other (TT-Entails in AIMA).

    A partial world that already breaks a sentence cannot become a model, so everything below it
    is skipped. Without that, 20 propositions would mean a million worlds.
    """
    basic = basic_facts(facts, rules)
    reasons: dict[Literal, list[tuple[Literal, ...]]] = {}
    for rule in rules:
        reasons.setdefault(rule.conclusion, []).append(rule.premises)
    sentences: list[_Implication | _OnlyIf] = [
        *(_Implication((), Literal(atom, value)) for atom, value in basic.items()),
        *(_Implication(rule.premises, rule.conclusion) for rule in rules),
        *(_OnlyIf(conclusion, tuple(why)) for conclusion, why in reasons.items()),
    ]
    about: dict[Atom, list[_Implication | _OnlyIf]] = defaultdict(list)
    for sentence in sentences:
        for atom in {literal.atom for literal in sentence.literals()}:
            about[atom].append(sentence)

    symbols = list(dict.fromkeys([*basic, *(c.atom for c in reasons), query]))
    world: dict[Atom, bool] = {}
    answers: list[bool] = []
    visited = 0

    def explore(depth: int) -> None:
        nonlocal visited
        if depth == len(symbols):
            answers.append(world[query])
            return
        atom = symbols[depth]
        for value in (True, False):
            visited += 1
            world[atom] = value
            if not any(sentence.is_broken(world) for sentence in about[atom]):
                explore(depth + 1)
        del world[atom]

    explore(0)
    return ModelCheck(
        answer=answers[0] if len(set(answers)) == 1 else None,
        propositions=len(symbols),
        visited=visited,
        models=len(answers),
    )
