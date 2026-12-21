from random import Random

import pytest

from app.ai.adversarial import (
    ParkingGame,
    ZoneOption,
    alpha_beta,
    chance_of_a_spot,
    minimax,
)
from app.services.zone_choice import recommend_zone
from tests.conftest import add_users, auth
from tests.test_search import insert_layout, layout  # noqa: F401 (fixture)


class Tree:
    """A game given as nested lists; the players take turns."""

    def __init__(self, tree):
        self.root = (tree, True)

    def is_max(self, state):
        return state[1]

    def moves(self, state):
        tree, is_max = state
        if not isinstance(tree, list):
            return []
        return [(str(i), (child, not is_max)) for i, child in enumerate(tree)]

    def evaluate(self, state):
        return state[0]


def count(tree):
    return sum(1 for _ in tree.evaluated())


def test_textbook_example():
    game = Tree([[3, 12, 8], [2, 4, 6], [14, 5, 2]])
    full, pruned = minimax(game, game.root, 9), alpha_beta(game, game.root, 9)
    assert full.value == pruned.value == 3
    assert full.best_child().move == pruned.best_child().move == "0"
    # 4 and 6 are skipped: after the 2, the second branch is already worse than 3.
    assert (count(full), count(pruned)) == (13, 11)
    assert [c.value for c in pruned.children[1].children] == [2, None, None]


def test_alpha_beta_equals_minimax_on_random_trees():
    rng = Random(3)
    saved = 0
    for _ in range(300):

        def grow(depth):
            if depth == 0:
                return rng.randint(0, 6)  # few values, so there are many ties
            return [grow(depth - 1) for _ in range(rng.randint(1, 4))]

        game = Tree(grow(4))
        full, pruned = minimax(game, game.root, 4), alpha_beta(game, game.root, 4)
        assert pruned.value == full.value
        assert pruned.best_child().move == full.best_child().move
        assert count(pruned) <= count(full)
        saved += count(full) - count(pruned)
    assert saved > 0


def random_zones(rng, fewest=3):
    zones = [
        ZoneOption(code, rng.choice((0, 1, 3, 8, 20)), rng.uniform(0.5, 1), rng.uniform(0.2, 1))
        for code in "ABCDEF"
    ]
    return zones if sum(z.free > 0 for z in zones) >= fewest else random_zones(rng, fewest)


@pytest.mark.parametrize("depth", [2, 3, 4])
def test_same_zone_with_fewer_nodes_in_the_parking_game(depth):
    rng = Random(depth)
    for _ in range(100):
        game = ParkingGame(random_zones(rng), rng.randint(1, 15))
        full, pruned = (s(game, game.start(), depth) for s in (minimax, alpha_beta))
        assert pruned.value == full.value
        assert pruned.best_child().move == full.best_child().move
        assert count(pruned) < count(full)


def test_chance_of_a_spot():
    assert chance_of_a_spot(0, 1) == 0
    assert chance_of_a_spot(5, 0) == 1
    assert chance_of_a_spot(1, 2) == pytest.approx(0.1353, abs=1e-4)
    chances = [chance_of_a_spot(5, rivals) for rivals in (1, 3, 6, 12)]
    assert chances == sorted(chances, reverse=True)


def test_the_game_prefers_a_safe_zone_over_a_popular_one_that_fills_up():
    popular = ZoneOption("A", free=4, convenience=1, attractiveness=1)
    quiet = ZoneOption("B", free=30, convenience=0.6, attractiveness=0.3)
    calm, busy = (recommend_zone([popular, quiet], rivals, 2) for rivals in (1, 10))
    assert calm.zones[0].code == "A"
    assert busy.zones[0].code == "B"
    risks = {z.code: z.risk for z in busy.zones}
    assert risks["A"] == 1 and risks["B"] < 0.05


def test_others_only_take_attractive_zones():
    zones = [ZoneOption(c, 5, 1, a) for c, a in zip("ABCDE", (1, 0.9, 0.8, 0.7, 0), strict=True)]
    game = ParkingGame(zones, 2)
    _, after = game.moves(game.start())[0]
    assert sorted(name for name, _ in game.moves(after)) == ["A", "B", "C"]


@pytest.fixture
def lot(db, layout):  # noqa: F811
    insert_layout(db, layout)
    add_users(db)


def recommend(api, user=None, **body):
    headers = auth(user) if user else {}
    return api.post("/api/adversarial/recommend-zone", json=body, headers=headers)


def test_recommend_zone(api, lot):
    body = recommend(api).json()
    assert body["recommended_zone"] == body["zones"][0]["zone"] == "A"  # closest to an entrance
    assert 0 <= body["risk"] < 0.01
    assert body["rivals_per_turn"] == 1  # nobody arrived in the empty lot
    assert body["alpha_beta"]["nodes"] < body["minimax"]["nodes"]
    for language, phrase in (("en", "not a true two-player game"), ("ka", "არა ნამდვილი")):
        assert phrase in body["explanation"][language]

    def nodes(tree):
        yield tree
        for child in tree["children"]:
            assert child["pruned"] or not tree["pruned"]  # nothing is seen below a pruned node
            yield from nodes(child)

    every = list(nodes(body["tree"]))
    assert len(every) == body["minimax"]["nodes"]
    assert sum(not n["pruned"] for n in every) == body["alpha_beta"]["nodes"]


def test_recommend_zone_uses_the_wish_and_the_rights(api, lot):
    assert recommend(api, preferred_zone="E").json()["recommended_zone"] == "E"
    student, disabled = (recommend(api, user=u).json()["zones"][0]["free"] for u in (1, 102))
    assert disabled > student
    # Even 77 free spots are no use if 100 cars may come: avoid the attractive zones.
    crowded = recommend(api, rivals_per_turn=100, depth=2).json()
    risks = {z["zone"]: z["risk"] for z in crowded["zones"]}
    assert crowded["recommended_zone"] != "A" and risks["A"] == 1
    assert recommend(api, preferred_zone="X").json()["detail"] == "errors.zone_not_found"
    assert recommend(api, depth=9).json()["detail"] == "errors.validation"
