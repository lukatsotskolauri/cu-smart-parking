"""Deterministic synthetic data: layout, road graph, users, timetable, parking history, prices
and simulated payments.

Pure Python: no database and no clock. ``generate(config)`` returns rows ready for a bulk
insert. Users, lectures and history each draw from their own random stream, so changing the
parameters of one section does not reshuffle the sections before it.
"""

from __future__ import annotations

import heapq
import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from random import Random
from typing import Any

from sqlalchemy.dialects.postgresql import Range

from app.ai.knowledge import TrustFacts, new_trust_score
from app.core.clock import TBILISI
from app.core.config import get_settings
from app.datasources.mock import campus
from app.datasources.mock.config import MockConfig, SectionConfig
from app.datasources.mock.names import FIRST_NAMES, LAST_NAMES, LECTURE_TITLES
from app.models import (
    BookingStatus,
    CampusFeatureKind,
    EventType,
    GraphNodeType,
    PaymentStatus,
    SpotType,
    UserRole,
)
from app.services.pricing import Band, Charges, Cost, PriceList, no_show_cost, nothing, price_stay
from app.services.punctuality import minutes_between
from app.services.tariffs import DEFAULT_BANDS, band_row, charges_of

Row = dict[str, Any]
PLATE_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


@dataclass
class MockDataset:
    """Rows per table, with explicit ids."""

    lots: list[Row] = field(default_factory=list)
    zones: list[Row] = field(default_factory=list)
    campus_features: list[Row] = field(default_factory=list)
    spots: list[Row] = field(default_factory=list)
    graph_nodes: list[Row] = field(default_factory=list)
    graph_edges: list[Row] = field(default_factory=list)
    users: list[Row] = field(default_factory=list)
    lectures: list[Row] = field(default_factory=list)
    bookings: list[Row] = field(default_factory=list)
    events: list[Row] = field(default_factory=list)
    tariffs: list[Row] = field(default_factory=list)
    payments: list[Row] = field(default_factory=list)


def generate(
    config: MockConfig, bands: tuple[Band, ...] = DEFAULT_BANDS, charges: Charges | None = None
) -> MockDataset:
    """``charges``: by default those of the settings of the app."""
    data = MockDataset()
    data.tariffs = [{"id": n, **band_row(b)} for n, b in enumerate(bands, start=1)]
    spot_distance = _build_layout(config, data)
    drivers = _build_users(config, data)
    _build_lectures(config, data)
    prices = PriceList(bands, TBILISI)
    _HistoryBuilder(config, data, drivers, spot_distance).build()
    _build_costs(data, prices, charges or charges_of(get_settings()))
    _build_trust_scores(config, data)
    return data


def _stream(config: MockConfig, section: str) -> Random:
    # String seeds are hashed with SHA-512, so they are stable between runs.
    return Random(f"{config.random_seed}:{section}")


# --------------------------------------------------------------------------- layout


class _Graph:
    def __init__(self, data: MockDataset) -> None:
        self._data = data
        self._neighbours: dict[int, list[tuple[int, float]]] = defaultdict(list)

    def node(
        self, code: str, kind: GraphNodeType, x: float, y: float, spot_id: int | None = None
    ) -> Row:
        row = {
            "id": len(self._data.graph_nodes) + 1,
            "code": code,
            "type": kind,
            "x": x,
            "y": y,
            "spot_id": spot_id,
        }
        self._data.graph_nodes.append(row)
        return row

    def chain(self, nodes: list[Row]) -> None:
        """Connect consecutive nodes with road segments."""
        for a, b in zip(nodes, nodes[1:], strict=False):
            # Rounded up: no road may be shorter than the straight line, or A* is not optimal.
            length = math.ceil(math.dist((a["x"], a["y"]), (b["x"], b["y"])) * 100 - 1e-6) / 100
            self._data.graph_edges.append(
                {
                    "id": len(self._data.graph_edges) + 1,
                    "from_node_id": a["id"],
                    "to_node_id": b["id"],
                    "length_m": length,
                }
            )
            self._neighbours[a["id"]].append((b["id"], length))
            self._neighbours[b["id"]].append((a["id"], length))

    def distances_from(self, sources: list[int]) -> dict[int, float]:
        """Driving distance from the nearest source to every reachable node (Dijkstra)."""
        best = dict.fromkeys(sources, 0.0)
        queue = [(0.0, node) for node in sources]
        while queue:
            distance, node = heapq.heappop(queue)
            if distance > best[node]:
                continue
            for other, length in self._neighbours[node]:
                candidate = distance + length
                if candidate < best.get(other, math.inf):
                    best[other] = candidate
                    heapq.heappush(queue, (candidate, other))
        return best


def _build_layout(config: MockConfig, data: MockDataset) -> dict[int, float]:
    """Create lots, sections, spots, the road graph and the campus map from ``campus.py``.

    Returns spot id -> how far the spot feels: the driving distance from the gate plus the
    walking distance to the main door, weighted by ``walking_weight``.
    """
    graph = _Graph(data)
    nodes = {"ENT-1": graph.node("ENT-1", GraphNodeType.ENTRANCE, *campus.GATE)}
    for code, (x, y) in campus.JUNCTIONS.items():
        nodes[code] = graph.node(code, GraphNodeType.INTERSECTION, x, y)
    for a, b in campus.CAMPUS_ROAD_SEGMENTS:
        graph.chain([nodes[a], nodes[b]])

    zone_id = 0
    for lot_id, lot in enumerate(config.lots, start=1):
        for section in lot.sections:
            zone_id += 1
            _build_section(config, data, graph, nodes, lot_id, lot.code, zone_id, section)

    node_distance = graph.distances_from([nodes["ENT-1"]["id"]])
    drive = {
        n["spot_id"]: node_distance[n["id"]] for n in data.graph_nodes if n["spot_id"] is not None
    }
    for spot in data.spots:
        spot["walk_m"] = round(math.dist((spot["x"], spot["y"]), campus.MAIN_DOOR), 1)
    effort = {s["id"]: drive[s["id"]] + config.walking_weight * s["walk_m"] for s in data.spots}
    for zone in data.zones:
        ends = (nodes[f"{zone['code']}-S"], nodes[f"{zone['code']}-E"])
        zone["entrance_distance_m"] = round(min(node_distance[n["id"]] for n in ends), 1)
    for lot_id, lot in enumerate(config.lots, start=1):
        data.lots.append(
            {
                "id": lot_id,
                "code": lot.code,
                "name_ka": lot.name_ka,
                "name_en": lot.name_en,
                "outline": [list(p) for p in campus.LOT_OUTLINES[lot.code]],
                "entrance_distance_m": min(
                    z["entrance_distance_m"] for z in data.zones if z["lot_id"] == lot_id
                ),
            }
        )
    _assign_spot_types(config, data, effort)
    _build_campus_features(data)
    return effort


def _unit(vector: tuple[float, float]) -> tuple[float, float]:
    length = math.hypot(*vector)
    return vector[0] / length, vector[1] / length


def _build_section(
    config: MockConfig,
    data: MockDataset,
    graph: _Graph,
    nodes: dict[str, Row],
    lot_id: int,
    lot_code: str,
    zone_id: int,
    section: SectionConfig,
) -> None:
    """One aisle and its spots: one for every stall painted in the campus picture.

    A car reaches a spot from the point of the aisle level with it; spots facing each other
    share that stop. The aisle is joined at both ends as configured.
    """
    aisle = campus.AISLES[section.code]
    centers = campus.stall_spots(section.code, lot_code)
    if len(centers) != section.spots:
        raise ValueError(f"{section.code}: {len(centers)} painted stalls, {section.spots} spots")
    ux, uy = _unit(aisle.direction)
    left = (uy, -ux)  # to the left of the direction on the screen (y grows downwards)
    if aisle.follows is not None:
        end = nodes[f"{aisle.follows}-E"]
        start = (end["x"], end["y"])
    else:
        start = aisle.start
    width, depth = config.spot_width_m, config.spot_depth_m

    def along(point: tuple[float, float]) -> float:
        return (point[0] - start[0]) * ux + (point[1] - start[1]) * uy

    def across(point: tuple[float, float]) -> float:
        return (point[0] - start[0]) * left[0] + (point[1] - start[1]) * left[1]

    def at(distance: float, side: float = 0.0) -> tuple[float, float]:
        return (
            round(start[0] + distance * ux + side * left[0], 2),
            round(start[1] + distance * uy + side * left[1], 2),
        )

    # Where each spot is met on the aisle: never before its start, nor at the very end.
    reach = [max(along(c), width / 2) for c in centers]
    length = max(reach) + width / 2
    cross = GraphNodeType.INTERSECTION
    if aisle.follows is not None:
        first = nodes[f"{aisle.follows}-E"]  # the aisle goes on where the other one ends
    else:
        first = graph.node(f"{section.code}-S", cross, *at(0))
    last = graph.node(f"{section.code}-E", cross, *at(length))
    nodes[f"{section.code}-S"], nodes[last["code"]] = first, last
    # One stop for spots that are met within half a spot of each other.
    levels: list[float] = []
    for distance in sorted(reach):
        if not levels or distance - levels[-1] > width / 2:
            levels.append(distance)
    stops = [
        graph.node(f"{section.code}-{k + 1:02d}", cross, *at(level))
        for k, level in enumerate(levels)
    ]
    graph.chain([first, *stops, last])
    if aisle.joins_start is not None:
        graph.chain([nodes[aisle.joins_start], first])
    if aisle.joins_end is not None:
        graph.chain([last, nodes[aisle.joins_end]])

    for number, ((x, y), distance) in enumerate(zip(centers, reach, strict=True), start=1):
        code = f"{section.code}-{number:03d}"
        spot_id = len(data.spots) + 1
        data.spots.append(
            {
                "id": spot_id,
                "zone_id": zone_id,
                "code": code,
                "type": SpotType.REGULAR,
                "x": x,
                "y": y,
                "walk_m": 0.0,  # filled in by _build_layout
                "is_active": True,
            }
        )
        stop = stops[max(k for k, level in enumerate(levels) if level <= distance + 1e-9)]
        graph.chain([stop, graph.node(code, GraphNodeType.SPOT, x, y, spot_id)])

    sides = [across(c) for c in centers]
    near, far = min(sides) - depth / 2, max(sides) + depth / 2
    lowest = min(0.0, min(along(c) for c in centers) - width / 2)
    outline = [at(lowest, near), at(length, near), at(length, far), at(lowest, far)]
    data.zones.append(
        {
            "id": zone_id,
            "lot_id": lot_id,
            "code": section.code,
            "name_ka": section.name_ka,
            "name_en": section.name_en,
            "x": min(x for x, _ in outline),
            "y": min(y for _, y in outline),
            "entrance_distance_m": 0.0,  # filled in by _build_layout
            "capacity": section.spots,
            "outline": [list(p) for p in outline],
        }
    )


def _assign_spot_types(config: MockConfig, data: MockDataset, effort: dict[int, float]) -> None:
    """Disabled spots are the best of every section. Then VIP spots, the best of the whole
    campus; then EV chargers and staff spots, the best that remain in every section."""

    def best(spots: list[Row]) -> list[Row]:
        free = [s for s in spots if s["type"] == SpotType.REGULAR]
        return sorted(free, key=lambda s: (effort[s["id"]], s["id"]))

    by_zone = defaultdict(list)
    for spot in data.spots:
        by_zone[spot["zone_id"]].append(spot)

    def per_zone(spot_type: SpotType, count) -> None:
        for spots in by_zone.values():
            for spot in best(spots)[: count(len(spots))]:
                spot["type"] = spot_type

    per_zone(SpotType.DISABLED, lambda n: round(n * config.disabled_spot_share))
    for spot in best(data.spots)[: round(len(data.spots) * config.vip_spot_share)]:
        spot["type"] = SpotType.VIP
    per_zone(SpotType.EV, lambda n: config.ev_spots_per_zone)
    per_zone(SpotType.STAFF, lambda n: round(n * config.staff_spot_share))


def _build_campus_features(data: MockDataset) -> None:
    def add(kind: CampusFeatureKind, code: str, ka: str, en: str, points, width=None) -> None:
        data.campus_features.append(
            {
                "id": len(data.campus_features) + 1,
                "kind": kind,
                "code": code,
                "name_ka": ka,
                "name_en": en,
                "points": [list(p) for p in points],
                "width_m": width,
            }
        )

    for road in campus.ROADS:
        kind = CampusFeatureKind.ROAD if road.is_campus else CampusFeatureKind.STREET
        add(kind, road.code, road.name_ka, road.name_en, road.points, road.width_m)
    for building in campus.BUILDINGS:
        add(
            CampusFeatureKind.BUILDING,
            building.code,
            building.name_ka,
            building.name_en,
            building.outline,
        )
    add(CampusFeatureKind.ENTRANCE, "ENT-1", "შესასვლელი", "Entrance", [campus.GATE])


# --------------------------------------------------------------------------- users


@dataclass(frozen=True)
class _Driver:
    """Hidden habits of a user. Not stored: the AI modules should infer them from history."""

    user_id: int
    role: UserRole
    has_ev: bool
    favourite_zone_id: int
    no_show_rate: float
    is_vip_member: bool = False


def _unique_plate(rng: Random, used: set[str]) -> str:
    """A plate like AA-123-BB that is not in ``used``."""
    while True:
        letters = "".join(rng.choices(PLATE_LETTERS, k=4))
        plate = f"{letters[:2]}-{rng.randint(0, 999):03d}-{letters[2:]}"
        if plate not in used:
            return plate


def _personal_no_show_rate(config: MockConfig, rng: Random) -> float:
    mean = config.no_show_rate
    if not 0 < mean < 1:
        return mean
    return rng.betavariate(
        mean * config.no_show_concentration, (1 - mean) * config.no_show_concentration
    )


def _build_users(config: MockConfig, data: MockDataset) -> list[_Driver]:
    rng = _stream(config, "users")
    roles = [
        role for role, share in config.role_shares for _ in range(round(config.user_count * share))
    ]
    roles += [UserRole.STUDENT] * (config.user_count - len(roles))
    rng.shuffle(roles)

    # Its own stream, so that the other users stay the same.
    vip_rng = _stream(config, "vip-members")
    drivers = []
    plates: set[str] = set()
    namesakes: dict[str, int] = defaultdict(int)
    for user_id, role in enumerate(roles, start=1):
        first_ka, first_en = rng.choice(FIRST_NAMES)
        last_ka, last_en = rng.choice(LAST_NAMES)
        mailbox = f"{first_en}.{last_en}"
        namesakes[mailbox] += 1
        if namesakes[mailbox] > 1:
            mailbox += str(namesakes[mailbox])
        plate = _unique_plate(rng, plates)
        plates.add(plate)
        is_member = role != UserRole.ADMIN and vip_rng.random() < config.vip_member_share
        data.users.append(
            {
                "id": user_id,
                "full_name": f"{first_ka} {last_ka}",
                "email": f"{mailbox}@{config.email_domain}",
                "role": role,
                "plate_number": plate,
                "trust_score": 100,
                "is_vip_member": is_member,
                "driver_cluster": None,
            }
        )
        drivers.append(
            _Driver(
                user_id=user_id,
                role=role,
                has_ev=rng.random() < config.ev_driver_share,
                favourite_zone_id=rng.randint(1, sum(len(lot.sections) for lot in config.lots)),
                no_show_rate=_personal_no_show_rate(config, rng),
                is_vip_member=is_member,
            )
        )
    return drivers


# --------------------------------------------------------------------------- timetable


def _history_days(config: MockConfig) -> list[date]:
    start = config.history_start
    return [start + timedelta(days=i) for i in range((config.history_end - start).days)]


def _pick_slots(config: MockConfig, rng: Random, count: int) -> list[int]:
    """Choose lecture slots for one day: mostly back to back, sometimes with one gap."""
    last_start = len(config.lecture_slots) - count
    first = rng.choices(range(last_start + 1), weights=config.first_slot_weights[: last_start + 1])[
        0
    ]
    slots = list(range(first, first + count))
    if count > 1 and first < last_start and rng.random() < config.gap_rate:
        gap_at = rng.randint(1, count - 1)
        slots = slots[:gap_at] + [s + 1 for s in slots[gap_at:]]
    return slots


def _build_lectures(config: MockConfig, data: MockDataset) -> None:
    rng = _stream(config, "lectures")
    days_by_weekday: dict[int, list[date]] = defaultdict(list)
    for day in _history_days(config):
        days_by_weekday[day.weekday()].append(day)

    for user in data.users:
        if user["role"] == UserRole.ADMIN:
            continue
        is_staff = user["role"] == UserRole.STAFF
        per_day = config.staff_lectures_per_day if is_staff else config.student_lectures_per_day
        for weekday in range(5):
            slots = _pick_slots(config, rng, rng.randint(*per_day))
            titles = rng.sample(LECTURE_TITLES, k=len(slots))
            for slot, title in zip(slots, titles, strict=True):
                start, end = config.lecture_slots[slot]
                data.lectures.append(
                    {
                        "id": len(data.lectures) + 1,
                        "user_id": user["id"],
                        "weekday": weekday,
                        "start_time": start,
                        "end_time": end,
                        "title": title,
                        "cancelled_dates": [
                            day
                            for day in days_by_weekday[weekday]
                            if rng.random() < config.lecture_cancel_rate or day in config.holidays
                        ],
                    }
                )


def build_timetables(config: MockConfig) -> dict[str, list[Row]]:
    """The weekly lectures of every seeded user by e-mail, without the rest of the data set:
    what the university timetable says, also after a driver changed their own schedule."""
    data = MockDataset()
    _build_users(config, data)
    _build_lectures(config, data)
    emails = {user["id"]: user["email"] for user in data.users}
    schedules: dict[str, list[Row]] = defaultdict(list)
    for lecture in data.lectures:
        schedules[emails[lecture["user_id"]]].append(lecture)
    return dict(schedules)


def other_timetable(config: MockConfig, user_id: int) -> list[Row]:
    """A schedule for a user who is not in the seed (made in the app or in a test)."""
    rng = Random(f"{config.random_seed}:timetable:{user_id}")
    lectures = []
    for weekday in range(5):
        slots = _pick_slots(config, rng, rng.randint(*config.student_lectures_per_day))
        for slot, title in zip(slots, rng.sample(LECTURE_TITLES, k=len(slots)), strict=True):
            start, end = config.lecture_slots[slot]
            lectures.append(
                {"weekday": weekday, "start_time": start, "end_time": end, "title": title}
            )
    return lectures


# --------------------------------------------------------------------------- history


@dataclass(frozen=True, order=True)
class _Claim:
    """The spot is wanted from ``start`` to ``end``, as agreed between two other moments.

    ``made_at`` is when the booking was created (or a walk-in arrived) and ``released_at`` when
    it was cancelled, declared a no-show, or the car left. Two claims conflict only if they
    coexisted, so a released spot can be taken again, but not by a booking made before that.
    """

    start: datetime
    end: datetime
    made_at: datetime
    released_at: datetime


@dataclass
class _Stay:
    """One planned visit and the claim it puts on a spot."""

    claim: _Claim
    driver: _Driver | None = None
    #: (enter, exit), or None when the car never arrives.
    parked: tuple[datetime, datetime] | None = None
    #: Set together with ``status`` when there is a booking.
    period: tuple[datetime, datetime] | None = None
    status: BookingStatus | None = None
    #: Plate of an unregistered visitor.
    plate: str | None = None
    #: Paid in advance, which is how drivers who are not members can book a VIP spot.
    prepaid: bool = False


def _at(day: date, moment: time) -> datetime:
    return datetime.combine(day, moment, tzinfo=TBILISI)


class _HistoryBuilder:
    def __init__(
        self,
        config: MockConfig,
        data: MockDataset,
        drivers: list[_Driver],
        spot_distance: dict[int, float],
    ) -> None:
        self.config = config
        self.data = data
        self.drivers = drivers
        self.spot_distance = spot_distance
        self.rng = _stream(config, "history")
        self.spot_zone = {s["id"]: s["zone_id"] for s in data.spots}
        self.spot_type = {s["id"]: s["type"] for s in data.spots}
        self.spots_by_type: dict[SpotType, list[int]] = defaultdict(list)
        for spot in data.spots:
            self.spots_by_type[spot["type"]].append(spot["id"])
        self.registered_plates = {u["plate_number"] for u in data.users}
        self.lectures: dict[tuple[int, int], list[Row]] = defaultdict(list)
        for lecture in data.lectures:
            self.lectures[lecture["user_id"], lecture["weekday"]].append(lecture)

    def build(self) -> None:
        for day in _history_days(self.config):
            # Nobody stays overnight, so spots can be tracked one day at a time.
            claims: dict[int, list[_Claim]] = defaultdict(list)
            for stay in sorted(self._plan_day(day), key=lambda s: s.claim):
                spot_id = self._choose_spot(stay, claims)
                if spot_id is None:
                    continue  # nothing free: the driver leaves
                claims[spot_id].append(stay.claim)
                self._record(stay, spot_id)
        self.data.events.sort(key=lambda e: e["timestamp"])
        for event_id, event in enumerate(self.data.events, start=1):
            event["id"] = event_id

    # --- planning ---

    def _minutes(self, bounds: tuple[int, int]) -> timedelta:
        return timedelta(seconds=self.rng.randint(bounds[0] * 60, bounds[1] * 60))

    def _between(self, start: datetime, end: datetime) -> datetime:
        return start + timedelta(seconds=self.rng.randint(0, int((end - start).total_seconds())))

    def _plan_day(self, day: date) -> list[_Stay]:
        day_off = day.weekday() >= 5 or day in self.config.holidays
        stays = []
        for driver in self.drivers:
            visit = self._day_off_visit(day) if day_off else self._workday_visit(driver, day)
            if visit is not None:
                stays.append(self._user_stay(driver, *visit))
        walk_ins = self.config.walk_ins_per_day_off if day_off else self.config.walk_ins_per_workday
        stays += [self._visitor_stay(day, day_off) for _ in range(self.rng.randint(*walk_ins))]
        return stays

    def _day_off_visit(self, day: date) -> tuple[datetime, datetime] | None:
        cfg, rng = self.config, self.rng
        if rng.random() >= cfg.day_off_visit_rate:
            return None
        hour = rng.randint(*cfg.day_off_visit_start_hours)
        start = _at(day, time(hour, rng.choice((0, 15, 30, 45))))
        return start, start + self._minutes(cfg.day_off_visit_minutes)

    def _workday_visit(self, driver: _Driver, day: date) -> tuple[datetime, datetime] | None:
        """From the start of the first lecture to the end of the last, or None."""
        cfg = self.config
        if self.rng.random() >= cfg.drive_rate:
            return None
        if driver.role == UserRole.ADMIN:
            return _at(day, cfg.office_hours[0]), _at(day, cfg.office_hours[1])
        held = [
            lecture
            for lecture in self.lectures[driver.user_id, day.weekday()]
            if day not in lecture["cancelled_dates"]
        ]
        if not held:
            return None
        return (
            _at(day, min(lecture["start_time"] for lecture in held)),
            _at(day, max(lecture["end_time"] for lecture in held)),
        )

    def _offset(self, bounds: tuple[int, int]) -> timedelta:
        """Like ``_minutes``, for bounds that may be negative."""
        return timedelta(seconds=self.rng.randint(bounds[0] * 60, bounds[1] * 60))

    def _user_stay(self, driver: _Driver, start: datetime, end: datetime) -> _Stay:
        """``start`` and ``end``: the first and the last lecture. Walk-ins keep the same habits
        as if they had booked."""
        cfg, rng = self.config, self.rng
        period = (
            start - timedelta(minutes=cfg.booking_margin_before_minutes),
            end + timedelta(minutes=cfg.booking_margin_after_minutes),
        )
        arrival = rng.random()
        if arrival < cfg.late_arrival_rate:
            enter = period[0] + self._minutes(cfg.late_arrival_minutes)
        elif arrival < cfg.late_arrival_rate + cfg.early_arrival_rate:
            enter = period[0] - self._minutes(cfg.early_arrival_minutes)
        else:
            spread = cfg.on_time_spread_minutes
            enter = period[0] + self._offset((-spread, spread))

        departure = rng.random()
        if departure < cfg.early_departure_rate:
            leave = period[1] - self._minutes(cfg.early_departure_minutes)
        elif departure < cfg.early_departure_rate + cfg.overstay_rate:
            leave = period[1] + self._minutes(cfg.overstay_minutes)
        else:
            leave = period[1] + self._offset(cfg.departure_offset_minutes)
        # Long enough for a leaving_soon event to fit inside the stay.
        leave = max(leave, enter + timedelta(minutes=cfg.leaving_soon_minutes[1] + 5))

        if rng.random() < cfg.registered_walk_in_rate:
            return _Stay(_Claim(enter, leave, enter, leave), driver=driver, parked=(enter, leave))

        created_at = self._booking_created_at(period[0])
        outcome = rng.random()
        if outcome < driver.no_show_rate:
            released_at = start + timedelta(minutes=cfg.no_show_grace_minutes)
            claim = _Claim(*period, created_at, released_at)
            return _Stay(claim, driver=driver, period=period, status=BookingStatus.NO_SHOW)
        if outcome < driver.no_show_rate + cfg.cancel_rate:
            claim = _Claim(*period, created_at, self._between(created_at, period[0]))
            return _Stay(claim, driver=driver, period=period, status=BookingStatus.CANCELLED)
        return _Stay(
            # A car that overstays blocks the spot beyond its booking.
            _Claim(min(period[0], enter), max(period[1], leave), created_at, leave),
            driver=driver,
            parked=(enter, leave),
            period=period,
            status=BookingStatus.CHECKED_OUT,
        )

    def _booking_created_at(self, period_start: datetime) -> datetime:
        if self.rng.random() < self.config.last_minute_booking_rate:
            return period_start - self._minutes((15, 60))
        day = period_start.date() - timedelta(days=self.rng.randint(1, 3))
        return self._between(_at(day, time(8)), _at(day, time(23)))

    def _visitor_stay(self, day: date, day_off: bool) -> _Stay:
        cfg, rng = self.config, self.rng
        in_morning = not day_off and rng.random() < cfg.walk_in_morning_share
        window = cfg.walk_in_morning_window if in_morning else cfg.walk_in_rest_window
        enter = self._between(_at(day, window[0]), _at(day, window[1]))
        leave = enter + self._minutes(cfg.walk_in_stay_minutes)
        plate = _unique_plate(rng, self.registered_plates)
        return _Stay(_Claim(enter, leave, enter, leave), parked=(enter, leave), plate=plate)

    # --- choosing a spot ---

    def _choose_spot(self, stay: _Stay, claims: dict[int, list[_Claim]]) -> int | None:
        """Compare some free spots the driver may use and take the one that feels closest."""
        cfg, rng, driver = self.config, self.rng, stay.driver
        pools = [SpotType.REGULAR]
        if driver is not None:
            if driver.has_ev:
                pools.insert(0, SpotType.EV)
            if driver.is_vip_member:
                pools.insert(0, SpotType.VIP)
            if driver.role == UserRole.DISABLED:
                pools.insert(0, SpotType.DISABLED)
            elif driver.role == UserRole.STAFF:
                pools.insert(0, SpotType.STAFF)
            if stay.period is not None and SpotType.VIP not in pools:
                # Staff may use it anyway; anybody else pays in advance (see _record).
                pools.append(SpotType.VIP)

        def felt_distance(spot_id: int) -> float:
            distance = self.spot_distance[spot_id] + rng.uniform(0, cfg.spot_choice_noise_m)
            if driver is not None and self.spot_zone[spot_id] == driver.favourite_zone_id:
                distance -= cfg.favourite_zone_bonus_m
            return distance

        claim = stay.claim
        # A flat loop, because this runs for every claim on every spot for every visit.
        taken = {
            spot_id
            for spot_id, others in claims.items()
            for other in others
            if claim.start < other.end
            and other.start < claim.end
            and claim.made_at < other.released_at
            and other.made_at < claim.released_at
        }
        for pool in pools:
            free = [spot_id for spot_id in self.spots_by_type[pool] if spot_id not in taken]
            if free:
                compared = rng.sample(free, k=min(cfg.spots_compared, len(free)))
                return min(compared, key=felt_distance)
        return None

    # --- recording ---

    def _record(self, stay: _Stay, spot_id: int) -> None:
        cfg, rng = self.config, self.rng
        user_id = stay.driver.user_id if stay.driver else None
        meta: Row = {"walk_in": True}
        if stay.plate:
            meta["plate"] = stay.plate

        def add_event(kind: EventType, when: datetime) -> None:
            self.data.events.append(
                {
                    "id": None,  # numbered chronologically at the end
                    "spot_id": spot_id,
                    "user_id": user_id,
                    "type": kind,
                    "timestamp": when,
                    "meta": meta,
                }
            )

        if stay.period is not None:
            driver = stay.driver
            stay.prepaid = (
                self.spot_type[spot_id] == SpotType.VIP
                and not driver.is_vip_member
                and driver.role != UserRole.STAFF
            )
            booking = self._add_booking(stay, spot_id)
            meta = {"booking_id": booking["id"]}
            if stay.status == BookingStatus.CANCELLED:
                add_event(EventType.CANCEL, stay.claim.released_at)
            elif stay.status == BookingStatus.NO_SHOW:
                add_event(EventType.NO_SHOW, stay.claim.released_at)

        if stay.parked is not None:
            enter, leave = stay.parked
            add_event(EventType.ENTER, enter)
            if rng.random() < cfg.leaving_soon_rate:
                add_event(EventType.LEAVING_SOON, leave - self._minutes(cfg.leaving_soon_minutes))
            add_event(EventType.EXIT, leave)

    def _add_booking(self, stay: _Stay, spot_id: int) -> Row:
        cfg, rng = self.config, self.rng
        start, end = stay.period
        enter, leave = stay.parked or (None, None)
        method = None
        if enter is not None:
            methods, weights = zip(*cfg.check_in_methods, strict=True)
            method = rng.choices(methods, weights=weights)[0]
        booking = {
            "id": len(self.data.bookings) + 1,
            "user_id": stay.driver.user_id,
            "spot_id": spot_id,
            "period": Range(start, end, bounds="[)"),
            "status": stay.status,
            "created_at": stay.claim.made_at,
            "checked_in_at": enter,
            "checked_out_at": leave,
            "check_in_method": method,
            "arrival_delta_minutes": minutes_between(enter, start) if enter else None,
            "departure_delta_minutes": minutes_between(leave, end) if leave else None,
            # Filled in by _build_costs; the key is needed by every row of a bulk insert.
            "final_cost": None,
            "cost_breakdown": None,
            "prepaid": stay.prepaid,
            "released_at": stay.claim.released_at,
        }
        self.data.bookings.append(booking)
        return booking


def _build_costs(data: MockDataset, prices: PriceList, charges: Charges) -> None:
    """The cost of every booking and the simulated payments: in advance for VIP spots of drivers
    who are not members, the rest (or a refund) when the booking is over."""
    spot_type = {s["id"]: s["type"] for s in data.spots}

    def pay(booking: Row, amount, when: datetime, *, prepay=False, refund=False) -> None:
        status = PaymentStatus.SIMULATED_REFUNDED if refund else PaymentStatus.SIMULATED_PAID
        data.payments.append(
            {
                "id": len(data.payments) + 1,
                "booking_id": booking["id"],
                "user_id": booking["user_id"],
                "amount": amount,
                "status": status,
                "is_prepayment": prepay,
                "created_at": when,
            }
        )

    for booking in data.bookings:
        kind = spot_type[booking["spot_id"]]
        start, end = booking["period"].lower, booking["period"].upper
        paid = 0
        if booking.pop("prepaid"):
            paid = price_stay(prices, kind, start, end, end, charges).total
            pay(booking, paid, booking["created_at"], prepay=True)
        released_at = booking.pop("released_at")
        cost: Cost
        if booking["status"] == BookingStatus.CANCELLED:
            cost, settled_at = nothing(charges), released_at
        elif booking["status"] == BookingStatus.NO_SHOW:
            cost, settled_at = no_show_cost(charges), released_at
        else:
            enter, leave = booking["checked_in_at"], booking["checked_out_at"]
            cost, settled_at = price_stay(prices, kind, enter, leave, end, charges), leave
        booking["final_cost"] = cost.total
        booking["cost_breakdown"] = cost.model_dump(mode="json")
        if cost.total > paid:
            pay(booking, cost.total - paid, settled_at)
        elif cost.total < paid:
            pay(booking, paid - cost.total, settled_at, refund=True)


def _build_trust_scores(config: MockConfig, data: MockDataset) -> None:
    """What the trust rules make of everything that happened before the demo starts."""
    bookings = {b["id"]: b for b in data.bookings}
    users = {u["id"]: u for u in data.users}
    # Here drivers have time until shortly after their first lecture starts.
    grace = config.booking_margin_before_minutes + config.no_show_grace_minutes
    for event in data.events:
        if event["timestamp"] >= config.demo_start:
            break
        booking = bookings.get(event["meta"].get("booking_id"))
        if booking is None:
            continue
        facts = TrustFacts(
            event=event["type"],
            at=event["timestamp"],
            start=booking["period"].lower,
            created_at=booking["created_at"],
            grace_minutes=grace,
        )
        user = users[booking["user_id"]]
        user["trust_score"] = new_trust_score(user["trust_score"], facts)
