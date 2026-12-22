"""The knowledge base: facts, rules written as logical implications, and what follows from them.

language.py    atoms, literals and their notation, e.g. VIP(spot) ∧ ¬VIPMember(user)
rules.json     the rules, their parameters and the words for them; edit the knowledge there
base.py        reads and checks the file, and fills in the values (grounding)
inference.py   forward chaining and propositional model checking
proof.py       which facts and rules led to a conclusion
parking.py     the questions of the app: may this booking be made, how does the trust score change

AI area: Knowledge
"""

from app.ai.knowledge.parking import (
    BookingFacts,
    Decision,
    KnowledgeChanges,
    TrustFacts,
    allowed_spot_types,
    ask_can_book,
    change_knowledge_base,
    decide_booking,
    knowledge_base,
    knowledge_changes,
    new_trust_score,
    original_knowledge_base,
    points,
    prove_trust_change,
)
from app.ai.knowledge.proof import Inference, Proof, ProofStep, RuleResult, Statement

__all__ = [
    "BookingFacts",
    "Decision",
    "Inference",
    "KnowledgeChanges",
    "Proof",
    "ProofStep",
    "RuleResult",
    "Statement",
    "TrustFacts",
    "allowed_spot_types",
    "ask_can_book",
    "change_knowledge_base",
    "decide_booking",
    "knowledge_base",
    "knowledge_changes",
    "original_knowledge_base",
    "new_trust_score",
    "points",
    "prove_trust_change",
]
