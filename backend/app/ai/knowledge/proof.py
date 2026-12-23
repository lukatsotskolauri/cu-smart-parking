"""Why something was concluded: the facts and the rules that lead to it, in both languages.

AI area: Knowledge
"""

from collections.abc import Iterator

from pydantic import BaseModel, Field

from app.ai.knowledge.base import KnowledgeBase, Situation
from app.ai.knowledge.inference import Chain, forward_chain
from app.ai.knowledge.language import Atom, GroundRule, Literal
from app.core.explanation import Explanation


class ConditionResult(BaseModel):
    text: Explanation
    holds: bool


class RuleResult(BaseModel):
    id: str
    fired: bool = Field(description="All conditions hold")
    conditions: list[ConditionResult]
    explanation: Explanation = Field(description="What the rule says when it fires")


class Statement(BaseModel):
    formula: str = Field(examples=["¬VIPMember(user)"])
    text: Explanation


class ProofStep(BaseModel):
    """One use of a rule: its premises are facts or conclusions of earlier steps."""

    rule_id: str
    premises: list[Statement]
    conclusion: Statement
    explanation: Explanation = Field(description="What the rule says")


class Obstacle(BaseModel):
    """A rule that could have led to the opposite, and why it did not."""

    rule_id: str
    because: Statement


class Proof(BaseModel):
    facts: list[Statement] = Field(description="Only those that the steps need")
    steps: list[ProofStep]
    not_fired: list[Obstacle] = Field(
        description="For a conclusion that holds because no rule says otherwise"
    )
    conclusion: Statement


class Inference:
    """Forward chaining for one situation, and everything there is to say about it."""

    def __init__(self, kb: KnowledgeBase, situation: Situation) -> None:
        self.kb = kb
        self.situation = situation
        self.rules = kb.ground(situation)
        self.chain: Chain = forward_chain(situation.facts, self.rules)

    # --- statements ---

    def facts(self) -> list[Statement]:
        return [self._state(Literal(a, value)) for a, value in self.situation.facts.items()]

    def _state(self, literal: Literal) -> Statement:
        words = self.kb.vocabulary[literal.atom.predicate]
        text = words.holds if literal.positive else words.fails
        return Statement(
            formula=str(literal),
            text=self.kb.say(text, self.situation.given, args=literal.atom.args),
        )

    def _premise(self, rule: GroundRule, index: int, *, holds: bool = True) -> Statement:
        """The premise as the rule wants it, or its opposite."""
        literal = rule.premises[index]
        if not holds:
            literal = literal.opposite
        if not literal.atom.is_comparison:
            return self._state(literal)
        premise = self.kb.rules[rule.id].premises[index]
        text = premise.text if holds else premise.otherwise
        return Statement(
            formula=str(literal), text=self.kb.say(text, self.situation.given, rule.values)
        )

    def _explain(self, rule: GroundRule) -> Explanation:
        return self.kb.say(self.kb.rules[rule.id].text, self.situation.given, rule.values)

    # --- rules ---

    def has_fired(self, rule: GroundRule) -> bool:
        return all(self.chain.holds(p) for p in rule.premises)

    def judge(self, rule: GroundRule) -> RuleResult:
        """The rule with its conditions traced back to facts."""
        return RuleResult(
            id=rule.id,
            fired=self.has_fired(rule),
            conditions=[
                ConditionResult(
                    text=self._premise(r, i).text, holds=self.chain.holds(r.premises[i])
                )
                for r, i in self._conditions(rule)
            ],
            explanation=self._explain(rule),
        )

    def _conditions(self, rule: GroundRule) -> Iterator[tuple[GroundRule, int]]:
        """The premises that may fail; for a conclusion of another rule, the ones of that rule."""
        for index, premise in enumerate(rule.premises):
            words = self.kb.vocabulary.get(premise.atom.predicate)
            if words and words.is_measure:
                continue
            sources = [r for r in self.rules if r.conclusion == premise]
            if len(sources) == 1:
                yield from self._conditions(sources[0])
            else:
                yield rule, index

    def _step(self, rule: GroundRule) -> ProofStep:
        return ProofStep(
            rule_id=rule.id,
            premises=[self._premise(rule, i) for i in range(len(rule.premises))],
            conclusion=self._state(rule.conclusion),
            explanation=self._explain(rule),
        )

    def steps(self) -> list[ProofStep]:
        """Every rule that fired, in that order."""
        return [self._step(rule) for rule in self.chain.fired]

    # --- proofs ---

    def prove(self, atom: Atom) -> Proof:
        """Why this atom is true or false."""
        goal = Literal(atom, self.chain.is_true(atom))
        needed, facts = self._trace(goal)
        return Proof(
            facts=[self._state(f) for f in facts],
            steps=[self._step(rule) for rule in self.chain.fired if rule in needed],
            not_fired=[] if needed else self._obstacles(goal.opposite),
            conclusion=self._state(goal),
        )

    def _trace(self, goal: Literal) -> tuple[list[GroundRule], list[Literal]]:
        """Backwards from the goal to the facts."""
        needed: list[GroundRule] = []
        facts: list[Literal] = []
        goals = [goal]
        # The list grows while the loop goes through it.
        for current in goals:
            for rule in self.chain.fired:
                if rule.conclusion != current or rule in needed:
                    continue
                needed.append(rule)
                for premise in rule.premises:
                    if premise.atom in self.chain.concludes:
                        goals.append(premise)
                    elif not premise.atom.is_comparison and premise not in facts:
                        facts.append(premise)
        return needed, facts

    def _obstacles(self, opposite: Literal) -> list[Obstacle]:
        """For every rule that concludes this, the first condition that does not hold."""
        obstacles = []
        for rule in self.rules:
            if rule.conclusion != opposite:
                continue
            source, index = next(
                (r, i) for r, i in self._conditions(rule) if not self.chain.holds(r.premises[i])
            )
            obstacles.append(
                Obstacle(rule_id=rule.id, because=self._premise(source, index, holds=False))
            )
        return obstacles
