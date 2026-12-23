"""The knowledge base: notation, forward chaining, model checking, proofs, the file and the API.

The rules of step 6 have their cases in ``test_rules.py``.
"""

import json
from dataclasses import replace
from datetime import timedelta
from itertools import product
from random import Random

import pytest

from app.ai.knowledge import (
    allowed_spot_types,
    ask_can_book,
    decide_booking,
    knowledge_base,
    prove_trust_change,
)
from app.ai.knowledge.base import KnowledgeBase, KnowledgeFile, Situation
from app.ai.knowledge.inference import basic_facts, check_models, forward_chain
from app.ai.knowledge.language import Atom, GroundRule, Literal, parse_literal, show
from app.ai.knowledge.parking import RULES_FILE
from app.core.config import Settings, get_settings
from app.models import Booking, EventType, Spot, SpotType, User, UserRole
from tests.conftest import auth
from tests.test_bookings_api import assert_error, at, book
from tests.test_rules import FAR, FINE, NEAR, set_trust, trust_facts

VIP_SPOT = {"spot_type": SpotType.VIP}


def test_every_rule_is_covered():
    """A new rule needs its own cases, here or in ``test_rules.py``."""
    assert list(knowledge_base().rules) == [
        "vip_spots",
        "disabled_spots",
        "staff_spots",
        "one_active_booking",
        "daily_limit",
        "low_trust",
        "low_trust_max_advance",
        "low_trust_in_peak_hours",
        "no_show",
        "early_cancel",
        "late_cancel",
        "check_in_on_time",
    ]


def test_rules_are_logical_implications():
    formulas = {rule.id: rule.formula for rule in knowledge_base().rules.values()}
    assert formulas["vip_spots"] == (
        "VIP(spot) ∧ ¬VIPMember(user) ∧ ¬Staff(user) ∧ ¬Prepaid(booking) → ¬CanBook(user, spot)"
    )
    assert formulas["no_show"] == "NoShow(booking) → Penalty(user, 10)"
    assert formulas["low_trust_max_advance"] == (
        "LowTrust(user) ∧ Peak(time) → MaxAdvance(user, low_trust_hours)"
    )


# --- notation ---


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("VIP(spot)", "VIP(spot)"),
        ("!VIPMember( user )", "¬VIPMember(user)"),
        ("MaxAdvance(user,90min)", "MaxAdvance(user, 1h 30min)"),
        ("score <= 50", "score ≤ 50"),
    ],
)
def test_notation(text, shown):
    assert str(parse_literal(text)) == shown
    assert parse_literal(shown.replace("1h 30min", "90min")) == parse_literal(text)


@pytest.mark.parametrize("text", ["", "vip(spot)", "VIP spot", "VIP()", "score < ", "¬a < b"])
def test_bad_notation(text):
    with pytest.raises(ValueError, match="not a"):
        parse_literal(text)


def test_opposites():
    assert str(parse_literal("score < 50").opposite) == "score ≥ 50"
    assert str(parse_literal("¬VIP(spot)").opposite) == "VIP(spot)"


def test_durations():
    assert show(timedelta(hours=1, seconds=1)) == "1h 1s"
    assert show(timedelta(minutes=-5)) == "-5min"
    assert show(timedelta(0)) == "0min"
    assert show(timedelta(minutes=90), {"h": "სთ", "min": "წთ", "s": "წმ"}) == "1 სთ 30 წთ"


# --- forward chaining ---


def fired(**changes) -> list[str]:
    _, inference, _ = ask_can_book(replace(FINE, **changes))
    return [step.rule_id for step in inference.steps()]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, []),
        (VIP_SPOT, ["vip_spots"]),
        ({**VIP_SPOT, "role": UserRole.DISABLED}, ["vip_spots"]),
        # Members, staff and anybody who pays in advance may book a VIP spot.
        ({**VIP_SPOT, "is_vip_member": True}, []),
        ({**VIP_SPOT, "role": UserRole.STAFF}, []),
        ({**VIP_SPOT, "prepaid": True}, []),
        ({"prepaid": True}, []),
        ({"is_vip_member": True}, []),
        # Conclusions of one rule are premises of the next one.
        ({"trust_score": 49, "in_peak": False}, ["low_trust"]),
        ({"trust_score": 49, **NEAR}, ["low_trust", "low_trust_max_advance"]),
        (
            {"trust_score": 49, **FAR},
            ["low_trust", "low_trust_max_advance", "low_trust_in_peak_hours"],
        ),
    ],
)
def test_forward_chaining(changes, expected):
    assert fired(**changes) == expected


def test_vip_membership_opens_vip_spots():
    assert SpotType.VIP not in allowed_spot_types(UserRole.STUDENT)
    assert allowed_spot_types(UserRole.STUDENT, is_vip_member=True) == {
        SpotType.REGULAR,
        SpotType.EV,
        SpotType.VIP,
    }


def test_several_objects_are_told_apart():
    """Rules speak about every user and every spot, not only about one of each."""
    kb = knowledge_base()
    facts = {
        Atom("VIP", ("a",)): True,
        Atom("VIP", ("b",)): False,
        Atom("VIPMember", ("nino",)): True,
        Atom("VIPMember", ("gio",)): False,
    }
    objects = {"user": ("nino", "gio"), "spot": ("a", "b"), "booking": ("b1",)}
    chain = forward_chain(facts, kb.ground(Situation("booking", facts, objects=objects)))
    can_book = {
        (user, spot): chain.is_true(Atom("CanBook", (user, spot)))
        for user, spot in product(objects["user"], objects["spot"])
    }
    assert [pair for pair, allowed in can_book.items() if not allowed] == [("gio", "a")]


# --- model checking ---


def test_model_checking_agrees_with_forward_chaining():
    """For every combination of the facts that matter."""
    results = set()
    for role, spot_type, member, trust, peak, start, active, that_day in product(
        UserRole, SpotType, (True, False), (49, 50), (True, False), (NEAR, FAR), (0, 1), (2, 3)
    ):
        facts = replace(
            FINE,
            role=role,
            spot_type=spot_type,
            is_vip_member=member,
            trust_score=trust,
            in_peak=peak,
            active_bookings=active,
            bookings_that_day=that_day,
            **start,
        )
        decision, _, check = ask_can_book(facts)
        assert check.answer is decision.allowed, facts
        assert check.models == 1  # complete facts leave no doubt
        results.add(check.answer)
    assert results == {True, False}


def naive_answer(facts, rules, query: Atom) -> bool | None:
    """The truth table without shortcuts, to check the clever version."""

    def holds(literal, world):
        return world[literal.atom] is literal.positive

    basic = basic_facts(facts, rules)
    symbols = list(dict.fromkeys([*basic, *(r.conclusion.atom for r in rules), query]))
    answers = set()
    for values in product((True, False), repeat=len(symbols)):
        world = dict(zip(symbols, values, strict=True))
        reasons = dict.fromkeys((r.conclusion for r in rules), False)
        for rule in rules:
            reasons[rule.conclusion] |= all(holds(p, world) for p in rule.premises)
        if all(world[a] is v for a, v in basic.items()) and all(
            holds(conclusion, world) is reason for conclusion, reason in reasons.items()
        ):
            answers.add(world[query])
    return answers.pop() if len(answers) == 1 else None


@pytest.mark.parametrize("seed", range(40))
def test_both_engines_on_random_rules(seed):
    rng = Random(seed)
    base = [Atom(f"Fact{n}", ()) for n in range(4)]
    derived = [Atom(f"Derived{n}", ()) for n in range(4)]
    signs = {atom: rng.random() < 0.5 for atom in derived}
    rules = []
    for n in range(rng.randint(3, 8)):
        target = rng.randrange(4)
        # Only earlier conclusions, so there are no circles.
        options = [Literal(a, rng.random() < 0.5) for a in base]
        options += [Literal(a, signs[a]) for a in derived[:target]]
        premises = tuple(rng.sample(options, rng.randint(1, 3)))
        conclusion = Literal(derived[target], signs[derived[target]])
        rules.append(GroundRule(str(n), premises, conclusion, {}))
    facts = {atom: rng.random() < 0.6 for atom in base}
    chain = forward_chain(facts, rules)
    for atom in {r.conclusion.atom for r in rules}:
        assert check_models(facts, rules, atom).answer is chain.is_true(atom)
        assert naive_answer(facts, rules, atom) is chain.is_true(atom)


def test_what_nobody_knows_stays_open():
    check = check_models({Atom("Known", ()): True}, [], Atom("Unknown", ()))
    assert (check.answer, check.models) == (None, 2)


# --- proofs ---


def test_a_refusal_is_proved_from_the_facts():
    decision, _ = decide_booking(replace(FINE, trust_score=49, **FAR))
    proof = decision.proof
    assert proof.conclusion.formula == "¬CanBook(user, spot)"
    assert [f.formula for f in proof.facts] == [
        "Advance(time, 1h 1s)",
        "Peak(time)",
        "TrustScore(user, 49)",
    ]
    assert [s.conclusion.formula for s in proof.steps] == [
        "LowTrust(user)",
        "MaxAdvance(user, 1h)",
        "¬CanBook(user, spot)",
    ]
    assert [p.formula for p in proof.steps[-1].premises] == [
        "MaxAdvance(user, 1h)",
        "Advance(time, 1h 1s)",
        "1h 1s > 1h",
    ]
    assert proof.steps[0].premises[1].text.en == "the trust score 49 is below 50"
    assert proof.not_fired == []


def test_every_premise_of_a_proof_is_known():
    """Nothing in a proof comes out of nowhere, and nothing in it is superfluous."""
    decision, _ = decide_booking(
        replace(FINE, spot_type=SpotType.VIP, trust_score=0, active_bookings=1, in_peak=False)
    )
    proof = decision.proof
    known = {f.formula for f in proof.facts}
    for step in proof.steps:
        for premise in step.premises:
            is_comparison = "(" not in premise.formula
            assert is_comparison or premise.formula in known
        known.add(step.conclusion.formula)
    # Low trust is true but does not matter outside of the peak hours.
    assert [s.rule_id for s in proof.steps] == ["vip_spots", "one_active_booking"]


def test_a_permission_says_why_no_rule_forbids_it():
    decision, refused = decide_booking(replace(FINE, trust_score=49, **NEAR))
    assert refused is None
    assert decision.proof.steps == []
    assert {o.rule_id: o.because.formula for o in decision.proof.not_fired} == {
        "vip_spots": "¬VIP(spot)",
        "disabled_spots": "¬DisabledSpot(spot)",
        "staff_spots": "¬StaffSpot(spot)",
        "one_active_booking": "0 < 1",
        "daily_limit": "0 < 3",
        "low_trust_in_peak_hours": "1h ≤ 1h",
    }


def test_trust_changes_are_proved():
    (proof,) = prove_trust_change(trust_facts(EventType.NO_SHOW, 15))
    assert [f.formula for f in proof.facts] == ["NoShow(booking)"]
    assert proof.conclusion.formula == "Penalty(user, 10)"
    assert proof.conclusion.text.en == "the driver loses 10 points"
    (proof,) = prove_trust_change(trust_facts(EventType.CANCEL, -29))
    assert [p.formula for p in proof.steps[0].premises][-1] == "29min < 30min"
    assert prove_trust_change(trust_facts(EventType.ENTER, 16)) == []


def test_all_words_can_be_said_in_both_languages():
    for spot_type, trust, start in product(SpotType, (0, 100), (NEAR, FAR)):
        facts = replace(FINE, spot_type=spot_type, trust_score=trust, **start)
        decision, inference, _ = ask_can_book(facts)
        text = decision.model_dump_json() + str(inference.facts())
        assert "{" not in "".join(t for f in inference.facts() for t in (f.text.ka, f.text.en))
        assert "None" not in text


# --- the file ---


def load(change) -> KnowledgeBase:
    data = json.loads(RULES_FILE.read_text(encoding="utf-8"))
    change(data)
    return KnowledgeBase(KnowledgeFile.model_validate(data))


def rule_of(data, rule_id) -> dict:
    return next(r for r in data["rules"] if r["id"] == rule_id)


def test_knowledge_changes_with_the_file():
    """Another limit and another rule, without touching the program."""

    def change(data):
        data["parameters"]["low_trust"]["value"] = 80
        rule_of(data, "vip_spots")["if"] = ["VIP(spot)", "¬VIPMember(user)", "Peak(time)"]

    kb = load(change)
    facts = replace(FINE, spot_type=SpotType.VIP, trust_score=70, in_peak=False).situation
    chain = forward_chain(facts.facts, kb.ground(facts))
    assert [rule.id for rule in chain.fired] == ["low_trust"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d["rules"].append(d["rules"][0]), "same id"),
        (lambda d: rule_of(d, "no_show").update({"then": "Penalty(user, amount)"}), "no value"),
        (lambda d: rule_of(d, "no_show").update({"if": ["Slept(user)"]}), "no words"),
        (lambda d: rule_of(d, "no_show").update({"then": "CanBook(user, spot)"}), "opposite"),
        (lambda d: rule_of(d, "vip_spots").update({"if": ["¬LowTrust(user)"]}), "opposite"),
        (lambda d: rule_of(d, "low_trust").update({"if": ["MaxAdvance(user, x)"]}), "depend"),
        (lambda d: rule_of(d, "low_trust").update({"if": ["3 < 5"]}), "two texts"),
        (lambda d: rule_of(d, "no_show").update({"then": "Penalty user"}), "not a formula"),
        (lambda d: rule_of(d, "daily_limit")["error"].update(params=["x"]), "unknown parameter"),
    ],
)
def test_bad_rules_are_refused(change, message):
    with pytest.raises(ValueError, match=message):
        load(change)


# --- API ---


@pytest.mark.usefixtures("parking")
class TestApi:
    def ask(self, api, user=1, spot=1, start=1.0, end=3.0, **more):
        body = {"spot_id": spot, "start": at(start), "end": at(end), **more}
        return api.post("/api/knowledge/can-book", json=body, headers=auth(user) if user else {})

    def test_a_denied_booking_carries_the_proof(self, api, db):
        set_trust(db, 49)
        decision = book(api, start=1.5, end=2).json()["decision"]
        assert [s["rule_id"] for s in decision["proof"]["steps"]] == [
            "low_trust",
            "low_trust_max_advance",
            "low_trust_in_peak_hours",
        ]
        assert set(decision["proof"]["conclusion"]["text"]) == {"ka", "en"}

    def test_vip_spots(self, api, db):
        """The new spot type and the membership work with the real tables."""
        db.get(Spot, 5).type = SpotType.VIP
        db.commit()
        assert_error(book(api, spot=5), 403, "errors.vip_prepay_required")
        db.get(User, 1).is_vip_member = True
        db.commit()
        assert book(api, spot=5).status_code == 201

    def test_paying_in_advance_opens_vip_spots(self, api, db):
        db.get(Spot, 5).type = SpotType.VIP
        db.commit()
        response = api.post(
            "/api/bookings",
            json={"spot_id": 5, "start": at(1), "end": at(3), "prepay": True},
            headers=auth(1),
        )
        assert response.status_code == 201
        # 10:00-12:00 on a Wednesday: peak, VIP price 5.00 per hour.
        assert response.json()["paid"] == "10.00"

    def test_staff_may_book_vip_spots(self, api, db):
        db.get(Spot, 5).type = SpotType.VIP
        db.commit()
        assert book(api, user=101, spot=5).status_code == 201

    def test_members_are_offered_vip_spots(self, api, db):
        for spot in (2, 3, 4, 5):
            db.get(Spot, spot).type = SpotType.VIP
        db.commit()
        params = {"start": at(1), "end": at(2)}
        url = "/api/spots/1/alternative"
        assert_error(api.get(url, params=params, headers=auth(1)), 404, "errors.no_free_spot")
        db.get(User, 1).is_vip_member = True
        db.commit()
        assert api.get(url, params=params, headers=auth(1)).json()["spot_id"] == 2

    def test_can_book(self, api, db):
        body = self.ask(api, spot=3).json()
        assert body["decision"]["allowed"] is False
        assert [s["rule_id"] for s in body["fired"]] == ["staff_spots"]
        assert "TrustScore(user, 100)" in [f["formula"] for f in body["facts"]]
        assert body["model_check"]["answer"] is False
        assert body["model_check"]["agrees"] is True
        assert body["spot_is_free"] is True
        assert db.query(Booking).count() == 0

    def test_it_agrees_with_a_real_booking(self, api):
        for user, spot in product((1, 101, 102), (1, 2, 3)):
            allowed = self.ask(api, user=user, spot=spot).json()["decision"]["allowed"]
            response = book(api, user=user, spot=spot)
            assert (response.status_code == 201) is allowed
            if allowed:
                booking = response.json()["id"]
                assert self.ask(api, user=user, spot=spot).json()["spot_is_free"] is False
                api.delete(f"/api/bookings/{booking}", headers=auth(user))

    def test_what_if(self, api):
        vip = self.ask(api, spot_type="vip").json()
        assert [s["rule_id"] for s in vip["fired"]] == ["vip_spots"]
        member = self.ask(api, spot_type="vip", is_vip_member=True).json()
        assert member["decision"]["allowed"] is True

    def test_about_another_user(self, api, app):
        assert self.ask(api, spot=3, user_id=101).json()["decision"]["allowed"] is True
        assert_error(self.ask(api, user_id=999), 404, "errors.user_not_found")
        secret = "x" * 40
        settings = Settings(_env_file=None, app_env="prod", jwt_secret=secret)
        app.dependency_overrides[get_settings] = lambda: settings
        assert_error(self.ask(api, user_id=2), 404, "errors.user_not_found")
        assert self.ask(api, user=103, user_id=2).status_code == 200  # an admin
        assert self.ask(api).status_code == 200

    def test_bad_questions(self, api):
        assert_error(self.ask(api, user=None), 401, "errors.not_authenticated")
        assert_error(self.ask(api, spot=999), 404, "errors.spot_not_found")
        assert_error(self.ask(api, end=1), 422, "errors.end_before_start")

    def test_trust(self, api, db):
        def ask(event, minutes):
            params = {"event": event, "minutes": minutes}
            return api.get("/api/knowledge/trust", params=params, headers=auth(1)).json()

        late = ask("cancel", -10)
        assert (late["before"], late["after"]) == (100, 95)
        assert late["proofs"][0]["conclusion"]["formula"] == "Penalty(user, 5)"
        assert ask("enter", 30)["proofs"] == []
        assert db.get(User, 1).trust_score == 100

    def test_rules(self, api):
        body = api.get("/api/knowledge/rules").json()
        assert len(body["rules"]) == len(knowledge_base().rules)
        assert body["parameters"]["low_trust_hours"] == "1h"
        assert not any("{" in t for r in body["rules"] for t in r["text"].values())
        assert {r["id"]: r["points"] for r in body["rules"]}["no_show"] == -10
