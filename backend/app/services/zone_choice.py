"""Recommends a zone for the peak hour with the game in ``app.ai.adversarial``.

AI area: Search
"""

import time
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import ceil, hypot

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.adversarial import GameNode, ParkingGame, ZoneOption, alpha_beta, minimax
from app.core.errors import AppError, ErrorKey
from app.core.explanation import Explanation
from app.datasources import DataSource, SpotStatus
from app.models import SpotType, Zone
from app.services.alternatives import open_spots

#: One turn of the other drivers stands for this many minutes.
TURN_MINUTES = 10
#: Arrivals are averaged over this many turns, because they come in waves.
OBSERVED_TURNS = 3
PARKED = (SpotStatus.OCCUPIED, SpotStatus.LEAVING_SOON)


@dataclass(frozen=True)
class Search:
    tree: GameNode
    nodes: int
    time_ms: float


@dataclass(frozen=True)
class ZoneRisk:
    code: str
    free: int
    #: Value of the game if our driver starts with this zone.
    value: float
    #: Chance of ending up without a spot in the worst case.
    risk: float


@dataclass(frozen=True)
class ZoneAdvice:
    rivals_per_turn: int
    minimax: Search
    alpha_beta: Search
    #: Best first.
    zones: list[ZoneRisk]
    explanation: Explanation


def recent_arrivals(source: DataSource, now: datetime) -> int:
    """Cars that arrived per turn lately, at least one."""
    before = source.get_current_occupancy(now - timedelta(minutes=TURN_MINUTES * OBSERVED_TURNS))
    parked_before = {s.spot_id for s in before.spots if s.status in PARKED}
    arrived = sum(
        s.status in PARKED and s.spot_id not in parked_before
        for s in source.get_current_occupancy(now).spots
    )
    return max(1, ceil(arrived / OBSERVED_TURNS))


def zone_options(
    session: Session,
    source: DataSource,
    types: Collection[SpotType],
    preferred_zone: str | None,
    start: datetime,
    duration: timedelta,
) -> list[ZoneOption]:
    zones = {z.id: z for z in session.scalars(select(Zone).order_by(Zone.code))}
    wish = next((z for z in zones.values() if z.code == preferred_zone), None)
    if preferred_zone is not None and wish is None:
        raise AppError(404, ErrorKey.ZONE_NOT_FOUND)
    free = Counter(
        zones[s.zone_id].code for s in open_spots(session, source, types, start, start + duration)
    )
    if not free:
        raise AppError(404, ErrorKey.NO_MATCHING_SPOT)

    def way(zone: Zone) -> float:
        return hypot(zone.x - wish.x, zone.y - wish.y) if wish else zone.entrance_distance_m

    farthest = max(map(way, zones.values())) or 1
    return [
        ZoneOption(
            code=zone.code,
            free=free[zone.code],
            # From 1 for the best zone down to 0.5 for the farthest one.
            convenience=1 - 0.5 * way(zone) / farthest,
            # Everybody else likes to be close to an entrance.
            attractiveness=1 / (1 + zone.entrance_distance_m / 50),
        )
        for zone in zones.values()
    ]


def recommend_zone(zones: list[ZoneOption], rivals_per_turn: int, depth: int) -> ZoneAdvice:
    game = ParkingGame(zones, rivals_per_turn)

    def run(search) -> Search:
        started = time.perf_counter()
        tree = search(game, game.start(), depth)
        elapsed = (time.perf_counter() - started) * 1000
        return Search(tree, sum(1 for _ in tree.evaluated()), elapsed)

    full, pruned = run(minimax), run(alpha_beta)
    free = {z.code: z.free for z in zones}
    ranking = [
        ZoneRisk(
            code=first.move,
            free=free[first.move],
            value=first.value,
            risk=1 - game.chance([first, *first.best_line()][-1].state),
        )
        for first in sorted(full.tree.children, key=lambda c: -c.value)
    ]
    return ZoneAdvice(rivals_per_turn, full, pruned, ranking, _explain(ranking[0], full, pruned))


def _explain(best: ZoneRisk, full: Search, pruned: Search) -> Explanation:
    risk = round(best.risk * 100)
    return Explanation(
        ka=f"რეკომენდებულია ზონა {best.code}: ახლა თქვენთვის იქ {best.free} თავისუფალი ადგილია. "
        f"ყველაზე ცუდ შემთხვევაში უადგილოდ დარჩენის რისკია {risk}%. Alpha-Beta-მ იგივე "
        f"გადაწყვეტილება {pruned.nodes} კვანძით მიიღო, Minimax-მა კი {full.nodes} კვანძით. "
        "ეს გამარტივებული უარესი შემთხვევის მოდელია და არა ნამდვილი ორმხრივი თამაში: სხვა "
        "მძღოლები სინამდვილეში თქვენ წინააღმდეგ არ თამაშობენ.",
        en=f"Zone {best.code} is recommended: it has {best.free} free spots for you now. In the "
        f"worst case, the risk of ending up without a spot is {risk}%. Alpha-Beta made the same "
        f"decision with {pruned.nodes} nodes, Minimax with {full.nodes}. This is a simplified "
        "worst-case model, not a true two-player game: other drivers do not really play "
        "against you.",
    )
