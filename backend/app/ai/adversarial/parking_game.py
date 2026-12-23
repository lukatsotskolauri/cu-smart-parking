"""The peak hour as a game: our driver picks a zone, the other drivers take the best spots.

This is a simplified worst case, not a true two-player game. Real drivers do not play against
us; they just want a good spot themselves. The model asks: how well do we do if they always
happen to go where it hurts most?

Turns alternate. Our driver chooses a zone, and later may stay with it or switch to the best
other one, which costs a detour. Then a group of other drivers fills up one of the most
attractive zones.

AI area: Search
"""

from dataclasses import dataclass, replace
from math import exp

#: The other drivers choose among this many zones, the most attractive ones with free spots.
ATTRACTIVE_ZONES = 3
#: What is left of the convenience after changing the zone on the way.
DETOUR_FACTOR = 0.8


@dataclass(frozen=True)
class ZoneOption:
    code: str
    #: Free spots that our driver may use.
    free: int
    #: 0..1, for our driver.
    convenience: float
    #: Greater than 0, for everybody else.
    attractiveness: float


@dataclass(frozen=True)
class ParkingState:
    #: Free spots per zone, in the order of the zones.
    free: tuple[int, ...]
    #: Index of the zone our driver is heading for; None before the first move.
    target: int | None = None
    detours: int = 0
    our_turn: bool = True


def chance_of_a_spot(free: int, expected_rivals: float) -> float:
    """P(fewer rivals than free spots), if their number is Poisson distributed."""
    probability, term = 0.0, exp(-expected_rivals)
    for k in range(free):
        probability += term
        term *= expected_rivals / (k + 1)
    return min(1.0, probability)


class ParkingGame:
    def __init__(self, zones: list[ZoneOption], rivals_per_turn: int) -> None:
        self.zones = zones
        self.rivals = rivals_per_turn
        self.by_attractiveness = sorted(
            range(len(zones)), key=lambda z: (-zones[z].attractiveness, z)
        )

    def start(self) -> ParkingState:
        return ParkingState(tuple(z.free for z in self.zones))

    def is_max(self, state: ParkingState) -> bool:
        return state.our_turn

    def moves(self, state: ParkingState) -> list[tuple[str, ParkingState]]:
        return self._our_moves(state) if state.our_turn else self._their_moves(state)

    def _our_moves(self, state: ParkingState) -> list[tuple[str, ParkingState]]:
        def go(zone: int) -> tuple[str, ParkingState]:
            detours = state.detours + (state.target not in (None, zone))
            after = replace(state, target=zone, detours=detours, our_turn=False)
            return self.zones[zone].code, after

        others = [go(z) for z, free in enumerate(state.free) if free and z != state.target]
        # Good moves first: that is what makes Alpha-Beta prune a lot.
        others.sort(key=lambda move: -self.evaluate(move[1]))
        return others if state.target is None else [go(state.target), *others[:1]]

    def _their_moves(self, state: ParkingState) -> list[tuple[str, ParkingState]]:
        with_space = [z for z in self.by_attractiveness if state.free[z]]
        options = with_space[:ATTRACTIVE_ZONES]
        if not options:
            return [("–", replace(state, our_turn=True))]
        options.sort(key=lambda z: z != state.target)  # our zone hurts most, so try it first
        moves = []
        for zone in options:
            free = list(state.free)
            free[zone] = max(0, free[zone] - self.rivals)
            moves.append((self.zones[zone].code, replace(state, free=tuple(free), our_turn=True)))
        return moves

    def chance(self, state: ParkingState) -> float:
        """That a spot is left in our zone, while the next group spreads over all zones with
        free spots, more of them to the attractive ones."""
        if state.target is None:
            return 0.0
        total = sum(
            z.attractiveness for z, free in zip(self.zones, state.free, strict=True) if free
        )
        free = state.free[state.target]
        if not free:
            return 0.0
        share = self.zones[state.target].attractiveness / total
        return chance_of_a_spot(free, self.rivals * share)

    def evaluate(self, state: ParkingState) -> float:
        if state.target is None:
            return 0.0
        convenience = self.zones[state.target].convenience * DETOUR_FACTOR**state.detours
        return self.chance(state) * convenience
