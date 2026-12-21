"""Assigns booking requests to spots and keeps the zones balanced.

Hard constraints
    - the spot type is allowed for the driver, and the spot is free for the whole period
    - overlapping requests get different spots
    - nobody stands in a zone above the load limit if they could be in one that stays below it
Soft constraints (the order in which values are tried)
    - the preferred zone, otherwise the closest one to it
    - spots reserved for the driver's role, so that regular ones stay free for others
    - a short way from the entrance

If not everybody can get a spot, some requests go to the waiting list: the later ones, and in
peak hours those with a lower trust score.

AI area: Optimization
"""

from collections import defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import cached_property

from app.ai.csp.solver import Stats, can_all_differ, solve
from app.ai.knowledge import allowed_spot_types
from app.models import SpotType, UserRole

Period = tuple[datetime, datetime]


@dataclass(frozen=True)
class Request:
    id: str
    role: UserRole
    trust_score: int
    start: datetime
    end: datetime
    preferred_zone: str | None
    in_peak: bool

    @property
    def period(self) -> Period:
        return self.start, self.end

    def overlaps(self, period: Period) -> bool:
        return self.start < period[1] and period[0] < self.end


@dataclass(frozen=True)
class ParkingSpot:
    id: int
    code: str
    type: SpotType
    zone: str
    #: Driving distance from the nearest entrance.
    distance_m: float


@dataclass(frozen=True)
class Plan:
    #: Request id -> spot; requests on the waiting list are missing.
    spots: dict[str, ParkingSpot]
    #: Requests that did not get their zone only because it would exceed the limit.
    moved_for_balance: frozenset[str]
    #: Zones where peak demand exceeds supply, so that higher trust scores chose first.
    contested_zones: tuple[str, ...]
    load_before: dict[str, float]
    load_after: dict[str, float]
    stats: Stats


class ZoneBalancer:
    """``free`` holds, for the period of every request, the spots of any type that are free
    all the time. The load of a zone during a period is the share of the other spots."""

    def __init__(
        self,
        requests: Sequence[Request],
        spots: Collection[ParkingSpot],
        free: Mapping[Period, Collection[int]],
        zone_gap: Callable[[str, str], float],
        load_limit: float,
    ) -> None:
        self.requests = {r.id: r for r in requests}
        self.arrival = {r.id: i for i, r in enumerate(requests)}
        self.spots = {s.id: s for s in spots}
        self.free = {period: frozenset(ids) for period, ids in free.items()}
        self.zone_gap = zone_gap
        self.load_limit = load_limit
        self.zone_size: dict[str, int] = defaultdict(int)
        for spot in spots:
            self.zone_size[spot.zone] += 1
        self.taken: dict[Period, dict[str, int]] = {}
        for period, ids in self.free.items():
            taken = dict(self.zone_size)
            for spot_id in ids:
                taken[self.spots[spot_id].zone] -= 1
            self.taken[period] = taken

        self.domains = {
            r.id: [s for s in self.free[r.period] if self._is_allowed(r, self.spots[s])]
            for r in requests
        }
        self.neighbours = {
            r.id: [o.id for o in requests if o.id != r.id and o.overlaps(r.period)]
            for r in requests
        }
        self.place = {r.id: self._places(r) for r in requests}

    # --- load of the zones ---

    def _load(
        self, period: Period, zone: str, assignment: Mapping[str, int], extra: int = 0
    ) -> float:
        added = {
            spot
            for request, spot in assignment.items()
            if self.spots[spot].zone == zone
            and spot in self.free[period]
            and self.requests[request].overlaps(period)
        }
        return (self.taken[period][zone] + len(added) + extra) / self.zone_size[zone]

    def _peak_loads(self, assignment: Mapping[str, int]) -> dict[str, float]:
        """The highest load of every zone in any of the periods."""
        return {
            zone: max((self._load(p, zone, assignment) for p in self.free), default=0.0)
            for zone in sorted(self.zone_size)
        }

    # --- preferences and priorities ---

    @staticmethod
    def _is_allowed(request: Request, spot: ParkingSpot) -> bool:
        return spot.type in allowed_spot_types(request.role)

    def _places(self, request: Request) -> dict[int, int]:
        """The position of every spot in the wish list of the request."""

        def key(spot_id: int) -> tuple:
            spot = self.spots[spot_id]
            wish = request.preferred_zone
            gap = 0 if wish is None else self.zone_gap(wish, spot.zone)
            is_reserved = spot.type not in allowed_spot_types(UserRole.STUDENT)
            return gap, not is_reserved, spot.distance_m, spot_id

        return {s: i for i, s in enumerate(sorted(self.domains[request.id], key=key))}

    @cached_property
    def contested(self) -> dict[str, str]:
        """Peak requests whose preferred zone has more demand than supply -> that zone."""
        found = {}
        for request in self.requests.values():
            zone = request.preferred_zone
            if zone is None or not request.in_peak:
                continue
            rivals = sum(
                self.requests[n].preferred_zone == zone for n in self.neighbours[request.id]
            )
            free = sum(self.spots[s].zone == zone for s in self.domains[request.id])
            room = int(self.load_limit * self.zone_size[zone]) - self.taken[request.period][zone]
            if rivals + 1 > min(free, room):
                found[request.id] = zone
        return found

    def _rank(self, request_id: str) -> tuple:
        """In contested zones, higher trust scores choose first; MRV decides the rest."""
        if request_id in self.contested:
            return 0, -self.requests[request_id].trust_score
        return 1, 0

    def _claim(self, request_id: str) -> tuple:
        """Who gets a spot at all, if there are not enough."""
        request = self.requests[request_id]
        return -request.trust_score if request.in_peak else 0, self.arrival[request_id]

    # --- solving ---

    def solve(self) -> Plan:
        stats = Stats()
        assignment = self._best_assignment(stats)
        self._balance(assignment)
        moved = {
            request
            for request, spot in assignment.items()
            if (wish := self.requests[request].preferred_zone) not in (None, self.spots[spot].zone)
            and any(self.spots[s].zone == wish for s in self._alternatives(request, assignment))
        }
        return Plan(
            spots={r: self.spots[assignment[r]] for r in self.requests if r in assignment},
            moved_for_balance=frozenset(moved),
            contested_zones=tuple(sorted(set(self.contested.values()))),
            load_before=self._peak_loads({}),
            load_after=self._peak_loads(assignment),
            stats=stats,
        )

    def _best_assignment(self, stats: Stats) -> dict[str, int]:
        everybody = [r for r in self.requests if self.domains[r]]
        solution = self._try(everybody, stats)
        if solution is not None:
            return solution
        # Not enough spots: add the requests one by one and skip those that no longer fit.
        served: list[str] = []
        best: dict[str, int] = {}
        for request in sorted(everybody, key=self._claim):
            solution = self._try([*served, request], stats)
            if solution is not None:
                served.append(request)
                best = solution
        return best

    def _try(self, requests: list[str], stats: Stats) -> dict[str, int] | None:
        chosen = set(requests)
        for request in requests:
            moment = self.requests[request].start
            present = [
                r for r in requests if self.requests[r].start <= moment < self.requests[r].end
            ]
            if not can_all_differ({r: self.domains[r] for r in present}):
                return None
        return solve(
            {r: self.domains[r] for r in requests},
            {r: [n for n in self.neighbours[r] if n in chosen] for r in requests},
            self._order_values,
            self._rank,
            stats,
        )

    def _order_values(
        self, request_id: str, domain: set[int], assignment: Mapping[str, int]
    ) -> list[int]:
        """The wish list, but spots in zones above the limit come last."""
        period = self.requests[request_id].period
        is_over = {
            zone: self._load(period, zone, assignment, extra=1) > self.load_limit
            for zone in self.zone_size
        }
        place = self.place[request_id]
        return sorted(domain, key=lambda s: (is_over[self.spots[s].zone], place[s]))

    def _alternatives(self, request_id: str, assignment: Mapping[str, int]) -> list[int]:
        used = {assignment[n] for n in self.neighbours[request_id] if n in assignment}
        used.add(assignment[request_id])
        return [s for s in self.place[request_id] if s not in used]

    def _balance(self, assignment: dict[str, int]) -> None:
        """Enforce the load limit in the final state.

        While searching, somebody may choose a zone that only later exceeds the limit. Move
        such requests, lowest claim first. Every move takes a car out of an overfull zone and
        overfills no other, so this comes to an end.
        """
        moved = True
        while moved:
            moved = False
            for request in sorted(assignment, key=self._claim, reverse=True):
                period = self.requests[request].period
                zone = self.spots[assignment[request]].zone
                if self._load(period, zone, assignment) <= self.load_limit:
                    continue
                affected = [p for p in self.free if self.requests[request].overlaps(p)]
                rest = {r: s for r, s in assignment.items() if r != request}
                for spot in self._alternatives(request, assignment):
                    target = self.spots[spot].zone
                    loads = [self._load(p, target, {**rest, request: spot}) for p in affected]
                    if target != zone and max(loads) <= self.load_limit:
                        assignment[request] = spot
                        moved = True
                        break
