"""Assigns a batch of booking requests with the solver in ``app.ai.csp``.

The result is a plan: nothing is booked.

AI area: Optimization
"""

from collections.abc import Sequence
from datetime import datetime, timedelta
from math import hypot
from random import Random

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.csp import ParkingSpot, Plan, Request, ZoneBalancer
from app.ai.search import distances_from
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.core.explanation import Explanation
from app.datasources import DataSource
from app.models import GraphNode, GraphNodeType, Lot, Spot, SpotType, UserRole, Zone
from app.services.alternatives import open_spots
from app.services.rules import is_peak
from app.services.spot_search import load_graph


def assign(
    session: Session, source: DataSource, requests: Sequence[Request], settings: Settings
) -> Plan:
    zones = {z.id: z for z in session.scalars(select(Zone))}
    lot_codes = dict(session.execute(select(Lot.id, Lot.code)).all())
    position = {z.code: (z.x, z.y) for z in zones.values()}
    if any(r.preferred_zone not in (None, *position) for r in requests):
        raise AppError(404, ErrorKey.ZONE_NOT_FOUND)

    entrances = session.scalars(
        select(GraphNode.id).where(GraphNode.type == GraphNodeType.ENTRANCE)
    ).all()
    graph = load_graph(session)
    distance = {
        graph.nodes[node_id].spot_id: meters
        for node_id, meters in distances_from(graph, entrances).items()
    }
    spots = [
        ParkingSpot(
            s.id,
            s.code,
            s.type,
            zones[s.zone_id].code,
            distance.get(s.id, zones[s.zone_id].entrance_distance_m),
            lot_codes.get(zones[s.zone_id].lot_id, ""),
        )
        for s in session.scalars(select(Spot).where(Spot.is_active))
    ]
    free = {
        period: [s.id for s in open_spots(session, source, list(SpotType), *period)]
        for period in {r.period for r in requests}
    }

    def zone_gap(a: str, b: str) -> float:
        (ax, ay), (bx, by) = position[a], position[b]
        return hypot(ax - bx, ay - by)

    return ZoneBalancer(requests, spots, free, zone_gap, settings.zone_load_limit).solve()


def explain_request(request: Request, plan: Plan) -> Explanation:
    spot = plan.spots.get(request.id)
    wish = request.preferred_zone
    if spot is None:
        return Explanation(
            ka="შესაბამისი ადგილი აღარ დარჩა, ამიტომ მოთხოვნა მოლოდინის სიაშია.",
            en="No suitable spot is left, so the request is on the waiting list.",
        )
    if wish is None:
        return Explanation(
            ka=f"სასურველი ზონა არ არის მითითებული. {spot.code} შესასვლელთან ახლოსაა.",
            en=f"No preferred zone. {spot.code} is close to the entrance.",
        )
    if spot.zone == wish:
        return Explanation(ka=f"სასურველი ზონა {wish}.", en=f"The preferred zone {wish}.")
    if request.id in plan.moved_for_balance:
        return Explanation(
            ka=f"ზონა {wish} ზღვარს გადააჭარბებდა, ამიტომ შეირჩა ზონა {spot.zone}.",
            en=f"Zone {wish} would exceed the load limit, so zone {spot.zone} was chosen.",
        )
    return Explanation(
        ka=f"ზონაში {wish} შესაბამისი ადგილი აღარ დარჩა, ამიტომ შეირჩა ზონა {spot.zone}.",
        en=f"Zone {wish} has no suitable spot left, so zone {spot.zone} was chosen.",
    )


def explain_plan(requests: Sequence[Request], plan: Plan, load_limit: float) -> Explanation:
    total, served = len(requests), len(plan.spots)
    happy = sum(r.id in plan.spots and plan.spots[r.id].zone == r.preferred_zone for r in requests)
    wishes = sum(r.preferred_zone is not None for r in requests)
    limit = round(load_limit * 100)
    ka = [f"ადგილი მიიღო {served} მოთხოვნამ {total}-დან, სასურველ ზონაში {happy}-მა {wishes}-დან."]
    en = [f"{served} of {total} requests got a spot, {happy} of {wishes} in the preferred zone."]
    if plan.contested_zones:
        names = ", ".join(plan.contested_zones)
        ka.append(
            f"პიკის საათებში ამ ზონებზე მოთხოვნა მიწოდებას აღემატება: {names}. "
            "იქ პირველად მაღალი სანდოობის მქონე მძღოლები ირჩევენ."
        )
        en.append(
            f"In peak hours, demand exceeds supply here: {names}. "
            "There, drivers with a higher trust score choose first."
        )
    over = [z for z, load in plan.load_after.items() if load > load_limit]
    over += [lot for lot, load in (plan.lot_load_after or {}).items() if load > load_limit]
    if over:
        names = ", ".join(over)
        ka.append(
            f"{limit}%-ზე მეტად დატვირთულია: {names}. იქ მხოლოდ ისინი მოხვდნენ, ვისთვისაც "
            "სხვა ზონაში ადგილი არ იყო."
        )
        en.append(
            f"Above {limit}%: {names}. Only drivers for whom no other zone had space were "
            "placed there."
        )
    else:
        ka.append(f"არც ერთი პარკინგი და სექცია არ აჭარბებს {limit}%-ს.")
        en.append(f"No lot and no section is above {limit}%.")
    return Explanation(ka=" ".join(ka), en=" ".join(en))


def sample_requests(
    zone_codes: Sequence[str], count: int, now: datetime, settings: Settings
) -> list[Request]:
    """Invented drivers for the demo; the same count always gives the same ones."""
    rng = Random(f"csp:{count}")
    roles = [UserRole.STUDENT, UserRole.STAFF, UserRole.DISABLED]
    requests = []
    for number in range(1, count + 1):
        start = now + timedelta(minutes=rng.choice((0, 0, 30)))
        end = start + timedelta(hours=rng.choice((1, 2)))
        requests.append(
            Request(
                id=f"R{number}",
                role=rng.choices(roles, weights=(80, 14, 6))[0],
                trust_score=rng.randint(20, 150),
                start=start,
                end=end,
                # The first zones are the most popular ones; some drivers do not mind.
                preferred_zone=rng.choices(
                    [None, *zone_codes], weights=[2, *range(len(zone_codes) + 1, 1, -1)]
                )[0],
                in_peak=is_peak(start, end, settings),
            )
        )
    return requests
