"""Plays the drivers of a plan minute by minute through the normal services.

Bookings go through ``BookingService`` (so the knowledge base decides), check-ins, leaving soon
and check-outs too, payments through ``payments``, and no-shows and automatic check-outs
through the background jobs. The map follows by itself: ``/ws/occupancy`` compares snapshots.
"""

import heapq
import logging
from collections import Counter, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import IntEnum, StrEnum
from random import Random
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.ai.csp import Request
from app.ai.knowledge import knowledge_base, points
from app.ai.search import distances_from
from app.core.clock import VirtualClock
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.core.explanation import Explanation
from app.datasources import DataSource
from app.models import (
    Booking,
    BookingStatus,
    CheckInMethod,
    GraphNode,
    GraphNodeType,
    Payment,
    PaymentStatus,
    Spot,
    SpotType,
    User,
    UserRole,
    Zone,
)
from app.services.agent import MINIMAX_DEPTH, forecast_loads
from app.services.alternatives import open_spots
from app.services.assignment import assign
from app.services.bookings import BookingService
from app.services.jobs import run_due_jobs
from app.services.rules import bookable_types, is_peak
from app.services.spot_search import best_spot, load_graph
from app.services.zone_choice import recent_arrivals, recommend_zone, zone_options
from app.simulation.metrics import Metrics
from app.simulation.plan import Driver, assign_users, draw
from app.simulation.scenarios import SIM_DAY, Scenario

logger = logging.getLogger(__name__)

Area = Literal["search", "optimization", "knowledge", "machine_learning"]
#: How often the loads are measured, in simulated minutes.
SAMPLE_MINUTES = 2
LOG_SIZE = 300


class Policy(StrEnum):
    #: CSP zone balancing, then A* within the zone.
    AI = "ai"
    #: Any free spot the driver may book.
    RANDOM = "random"


class Step(IntEnum):
    """In this order within a minute: spots are freed before they are asked for."""

    LEAVE = 0
    ANNOUNCE = 1
    ARRIVE = 2
    SCENE = 3
    REQUEST = 4


@dataclass(frozen=True)
class LogEntry:
    #: Counts from 1 within a run, so the panel can ask for what is new.
    seq: int
    at: datetime
    #: The AI area that decided; None for what the scenario does or a random choice.
    area: Area | None
    kind: str
    text: Explanation


class Engine:
    def __init__(
        self,
        scenario: Scenario,
        policy: Policy,
        *,
        session_factory: sessionmaker[Session],
        source: DataSource,
        clock: VirtualClock,
        settings: Settings,
        seed: int = 1,
        day=SIM_DAY,
        on_log: Callable[[LogEntry], None] | None = None,
    ) -> None:
        self.scenario = scenario
        self.policy = policy
        self.factory = session_factory
        self.source = source
        self.clock = clock
        self.settings = settings
        self.seed = seed
        self.start = datetime.combine(day, scenario.start, clock.tz)
        self.end = self.start + timedelta(minutes=scenario.minutes)
        self.now = self.start
        self.finished = False
        self.metrics = Metrics()
        self.log: deque[LogEntry] = deque(maxlen=LOG_SIZE)
        self.on_log = on_log
        self.drivers: list[Driver] = []
        self.users: list[int] = []
        self._queue: list[tuple[datetime, int, int, int]] = []
        self._order = 0
        self._rng = Random(f"choice:{seed}")
        self._booked: dict[int, Driver] = {}
        self._no_shows: set[int] = set()
        self._forecast: dict[datetime, dict[str, float]] = {}
        self._judged_hours: set[datetime] = set()
        self._logged = 0
        self._rivals: tuple[datetime, int] | None = None
        self._advice: dict[tuple, str] = {}

    # --- set up ---

    def setup(self) -> None:
        """Draw the drivers, find them users, close sections, and stand at the start."""
        with self.factory() as session:
            zones = list(session.scalars(select(Zone.code).order_by(Zone.code)))
            self.drivers = draw(self.scenario, self.start.date(), self.seed, zones)
            pool = list(
                session.scalars(
                    select(User.id).where(User.role != UserRole.ADMIN).order_by(User.id)
                )
            )
            Random(f"users:{self.seed}").shuffle(pool)
            needed = assign_users(self.drivers, len(pool), self.settings.booking_max_per_day)
            pool += self._extra_users(session, needed - len(pool))
            self.users = pool

            entrances = session.scalars(
                select(GraphNode.id).where(GraphNode.type == GraphNodeType.ENTRANCE)
            ).all()
            graph = load_graph(session)
            self.drive = {
                graph.nodes[node].spot_id: meters
                for node, meters in distances_from(graph, entrances).items()
                if graph.nodes[node].spot_id is not None
            }
            self.walk = dict(session.execute(select(Spot.id, Spot.walk_m)).all())
            self.code = dict(session.execute(select(Spot.id, Spot.code)).all())

            for code in self.scenario.closed_zones:
                closed = session.scalars(
                    select(Spot).join(Zone, Zone.id == Spot.zone_id).where(Zone.code == code)
                ).all()
                for spot in closed:
                    spot.is_active = False
                self._say(
                    None,
                    "zone_closed",
                    ka=f"სექცია {code} სარემონტოდ დაიკეტა ({len(closed)} ადგილი).",
                    en=f"Section {code} is closed for maintenance ({len(closed)} spots).",
                )
            session.commit()

        for driver in self.drivers:
            self._push(driver.request_at, Step.REQUEST, driver.n)
        if self.scenario.mass_exit:
            at = datetime.combine(self.start.date(), self.scenario.mass_exit.at, self.clock.tz)
            self._push(at, Step.SCENE, -1)
        self.clock.set(self.start)

    def _extra_users(self, session: Session, count: int) -> list[int]:
        """More drivers than the seed has: a surge. They go away with the reset."""
        taken = set(session.scalars(select(User.plate_number)))
        made = []
        number = 0
        while len(made) < count:
            number += 1
            plate = f"SM-{number:03d}-DR"
            if plate in taken:
                continue
            user = User(
                full_name=f"Sim {number}",
                email=f"sim{number}.{self.seed}@sim.cu.example",
                role=UserRole.STUDENT,
                plate_number=plate,
                trust_score=100,
            )
            session.add(user)
            made.append(user)
        session.flush()
        return [u.id for u in made]

    # --- time ---

    def _push(self, at: datetime, step: Step, n: int) -> None:
        self._order += 1
        heapq.heappush(self._queue, (at, step, self._order, n))

    def advance(self, minutes: int) -> None:
        """Play this many simulated minutes, or up to the end."""
        with self.factory() as session:
            for _ in range(minutes):
                if self.now >= self.end:
                    self._finish(session)
                    return
                self._minute(session, self.now)
                self.now += timedelta(minutes=1)
            if self.now >= self.end:
                self._finish(session)

    def _finish(self, session: Session) -> None:
        if not self.finished:
            self._sample(session, self.now)
            self.finished = True

    def _minute(self, session: Session, t: datetime) -> None:
        self.clock.set(t)
        # Without the source: lecture notices are no part of a scenario.
        run_due_jobs(session, t, self.settings)
        due: dict[Step, list[int]] = {step: [] for step in Step}
        while self._queue and self._queue[0][0] <= t:
            _, step, _, n = heapq.heappop(self._queue)
            due[Step(step)].append(n)
        for n in due[Step.LEAVE]:
            self._leave(session, self.drivers[n], t)
        for n in due[Step.ANNOUNCE]:
            self._announce(session, self.drivers[n], t)
        for n in due[Step.ARRIVE]:
            self._arrive(session, self.drivers[n], t)
        if due[Step.SCENE]:
            self._mass_exit(session, t)
        if due[Step.REQUEST]:
            self._serve(session, [self.drivers[n] for n in due[Step.REQUEST]], t)
        minute = int((t - self.start).total_seconds() // 60)
        if minute % SAMPLE_MINUTES == 0:
            self._sample(session, t)

    # --- the decision log ---

    def _say(self, area: Area | None, kind: str, *, ka: str, en: str) -> None:
        self._logged += 1
        entry = LogEntry(self._logged, self.now, area, kind, Explanation(ka=ka, en=en))
        self.log.append(entry)
        if self.on_log:
            self.on_log(entry)

    # --- bookings ---

    def _user(self, session: Session, driver: Driver) -> User:
        return session.get_one(User, self.users[driver.user])

    def _service(self, session: Session) -> BookingService:
        return BookingService(session, self.source, self.clock, self.settings)

    def _wanted_types(self, user: User, driver: Driver) -> tuple[bool, list[frozenset[SpotType]]]:
        """Whether the driver pays in advance, and the spot types to try, best first."""
        member = user.is_vip_member or user.role == UserRole.STAFF
        prepay = driver.prepay_vip and not member
        allowed = bookable_types(user, prepaid=prepay)
        if prepay:
            return True, [frozenset({SpotType.VIP}), allowed]
        # A charger or a dearer VIP spot only if nothing else is free.
        return False, [allowed - {SpotType.EV, SpotType.VIP}, allowed]

    def _serve(self, session: Session, batch: list[Driver], t: datetime) -> None:
        self.metrics.requests += len(batch)
        zones: dict[int, str | None] = {}
        if self.policy == Policy.AI:
            zones = self._balance(session, batch)
        for driver in batch:
            user = self._user(session, driver)
            if self.policy == Policy.AI:
                self._book_with_search(session, driver, user, zones.get(driver.n))
            else:
                self._book_at_random(session, driver, user)

    def _balance(self, session: Session, batch: list[Driver]) -> dict[int, str | None]:
        """CSP: the section for every request of this minute, within the load limit."""
        requests = []
        for driver in batch:
            user = self._user(session, driver)
            in_peak = is_peak(driver.start, driver.end, self.settings)
            wish = self._contested_wish(session, driver, user) if in_peak else driver.preferred_zone
            requests.append(
                Request(
                    id=str(driver.n),
                    role=user.role,
                    trust_score=user.trust_score,
                    start=driver.start,
                    end=driver.end,
                    preferred_zone=wish,
                    in_peak=in_peak,
                )
            )
        try:
            plan = assign(session, self.source, requests, self.settings)
        except AppError:
            return {}
        moved = Counter(
            (r.preferred_zone, plan.spots[r.id].zone)
            for r in requests
            if r.id in plan.moved_for_balance
        )
        limit = round(self.settings.zone_load_limit * 100)
        for (wish, zone), count in moved.items():
            self._say(
                "optimization",
                "csp_moved",
                ka=f"CSP-მ {count} მოთხოვნა გადაიტანა {wish}-დან {zone}-ში: {wish} "
                f"{limit}%-ს გადააჭარბებდა.",
                en=f"CSP moved {count} request{'s' if count > 1 else ''} from {wish} to {zone}: "
                f"{wish} would be above {limit}%.",
            )
        return {int(r.id): plan.spots[r.id].zone if r.id in plan.spots else None for r in requests}

    def _contested_wish(self, session: Session, driver: Driver, user: User) -> str | None:
        """Minimax at peak hours: if the wished section has fewer free spots than cars arrive
        in one turn, the worst case decides where to try instead."""
        wish = driver.preferred_zone
        free = {z.code: z.free for z in self.metrics.zones}
        if wish is None:
            return None
        if self._rivals is None or self._rivals[0] != self.now:
            self._rivals = (self.now, recent_arrivals(self.source, self.now))
        rivals = self._rivals[1]
        if free.get(wish, 0) > rivals:
            return wish
        types = self._wanted_types(user, driver)[1][0]
        key = (self.now, wish, types)
        if key not in self._advice:
            try:
                options = zone_options(
                    session, self.source, types, wish, driver.start, driver.end - driver.start
                )
                advice = recommend_zone(options, rivals, MINIMAX_DEPTH)
            except AppError:
                return wish
            best = advice.zones[0]
            self._advice[key] = best.code
            if best.code != wish:
                risk = round(best.risk * 100)
                self._say(
                    "search",
                    "minimax",
                    ka=f"Minimax/Alpha-Beta: {wish}-ში {free.get(wish, 0)} ადგილია, 10 წუთში კი "
                    f"{rivals} მანქანა მოდის. საუკეთესოა {best.code} ({best.free} თავისუფალი, "
                    f"უარეს შემთხვევაში რისკი {risk}%).",
                    en=f"Minimax/Alpha-Beta: {wish} has {free.get(wish, 0)} spots and "
                    f"{rivals} cars arrive per 10 minutes. {best.code} is the best choice "
                    f"({best.free} free, worst-case risk {risk}%).",
                )
        return self._advice[key]

    def _book_with_search(
        self, session: Session, driver: Driver, user: User, zone: str | None
    ) -> None:
        prepay, tries = self._wanted_types(user, driver)
        for _attempt in range(2):  # a parallel booking may take the spot in between
            choice = None
            # The section of the CSP first, with the cheaper types first.
            for where in (zone, None) if zone else (None,):
                for types in tries:
                    try:
                        choice = best_spot(
                            session,
                            self.source,
                            types,
                            driver.start,
                            driver.end,
                            congestion_weight=self.settings.search_congestion_weight,
                            walking_weight=self.settings.search_walking_weight,
                            zone=where,
                        )
                        break
                    except AppError:
                        continue
                if choice:
                    break
            if choice is None:
                self._no_spot(driver, user)
                return
            booked = self._book(
                session, driver, user, choice.spot_id, prepay and choice.spot_type == SpotType.VIP
            )
            if booked is not False:
                if booked:
                    self._say(
                        "search",
                        "astar",
                        ka=f"A*-მა {user.full_name}-ს აურჩია {choice.spot_code}: "
                        f"შესასვლელიდან {round(self.drive.get(choice.spot_id, 0))} მ, "
                        f"მთავარ კორპუსამდე {round(choice.walk_m)} მ.",
                        en=f"A* chose {choice.spot_code} for {user.full_name}: "
                        f"{round(self.drive.get(choice.spot_id, 0))} m from the entrance, "
                        f"{round(choice.walk_m)} m to the main building.",
                    )
                return

    def _book_at_random(self, session: Session, driver: Driver, user: User) -> None:
        prepay, tries = self._wanted_types(user, driver)
        allowed = tries[-1]
        for _attempt in range(2):
            free = open_spots(session, self.source, allowed, driver.start, driver.end)
            if not free:
                self._no_spot(driver, user)
                return
            spot = self._rng.choice(sorted(free, key=lambda s: s.id))
            if (
                self._book(session, driver, user, spot.id, prepay and spot.type == SpotType.VIP)
                is not False
            ):
                return

    def _no_spot(self, driver: Driver, user: User) -> None:
        self.metrics.no_spot += 1
        self._say(
            "search" if self.policy == Policy.AI else None,
            "no_spot",
            ka=f"{user.full_name}-სთვის თავისუფალი ადგილი არ მოიძებნა.",
            en=f"No free spot for {user.full_name}.",
        )

    def _book(
        self, session: Session, driver: Driver, user: User, spot_id: int, prepay: bool
    ) -> bool | None:
        """True: booked; None: refused for good; False: the spot was just taken, try again."""
        try:
            booking = self._service(session).create(
                user, spot_id, driver.start, driver.end, prepay=prepay
            )
        except AppError as error:
            session.rollback()
            if error.key == ErrorKey.SPOT_TAKEN:
                return False
            if error.decision is not None:
                self.metrics.refused += 1
                reason = error.decision.explanation
                self._say(
                    "knowledge",
                    "refused",
                    ka=f"ცოდნის ბაზამ {user.full_name}-ს უარი უთხრა: {reason.ka}",
                    en=f"The knowledge base refused {user.full_name}: {reason.en}",
                )
            else:
                self.metrics.no_spot += 1
            return None
        driver.booking_id = booking.id
        self._booked[booking.id] = driver
        self.metrics.booked += 1
        self.metrics.booked_at.append(self.now)
        self.metrics.drive_m += self.drive.get(spot_id, 0.0)
        self.metrics.walk_m += self.walk.get(spot_id, 0.0)
        if driver.arrive_at is not None:
            self._push(max(driver.arrive_at, self.now), Step.ARRIVE, driver.n)
            if driver.announce_at:
                self._push(driver.announce_at, Step.ANNOUNCE, driver.n)
            self._push(driver.leave_at, Step.LEAVE, driver.n)
        if self.policy == Policy.RANDOM:
            self._say(
                None,
                "random",
                ka=f"შემთხვევით: {user.full_name} → {self.code.get(spot_id)}.",
                en=f"At random: {user.full_name} got {self.code.get(spot_id)}.",
            )
        return True

    # --- at the spot ---

    def _arrive(self, session: Session, driver: Driver, t: datetime) -> None:
        if driver.booking_id is None:
            return
        user = self._user(session, driver)
        method = self._rng.choice((CheckInMethod.QR, CheckInMethod.PLATE))
        try:
            booking = self._service(session).check_in(user, driver.booking_id, method)
        except AppError:
            session.rollback()  # too late: the job has made it a no-show
            return
        self.metrics.check_ins += 1
        if abs(booking.arrival_delta_minutes or 0) <= self.settings.punctuality_tolerance_minutes:
            self.metrics.on_time += 1

    def _announce(self, session: Session, driver: Driver, t: datetime) -> None:
        if driver.booking_id is None or driver.announce_at != t:
            return  # planned again by a lecture that ended
        minutes = max(1, round((driver.leave_at - t).total_seconds() / 60))
        try:
            self._service(session).announce_leaving(
                self._user(session, driver), driver.booking_id, minutes
            )
        except AppError:
            session.rollback()

    def _leave(self, session: Session, driver: Driver, t: datetime) -> None:
        if driver.booking_id is None or driver.leave_at != t:
            return
        user = self._user(session, driver)
        service = self._service(session)
        booking = session.get_one(Booking, driver.booking_id)
        session.refresh(booking)
        if booking.status == BookingStatus.CHECKED_IN:
            try:
                service.check_out(user, booking.id)
            except AppError:
                session.rollback()
                return
        if booking.status != BookingStatus.CHECKED_OUT:
            return
        self.metrics.check_outs += 1
        try:
            service.pay(user, booking.id)  # simulated, as everywhere
        except AppError:
            session.rollback()  # nothing due, e.g. paid in advance

    def _mass_exit(self, session: Session, t: datetime) -> None:
        scene = self.scenario.mass_exit
        assert scene is not None
        parked = session.scalars(
            select(Booking.id)
            .join(Spot, Spot.id == Booking.spot_id)
            .join(Zone, Zone.id == Spot.zone_id)
            .where(
                Zone.code == scene.zone,
                Booking.status == BookingStatus.CHECKED_IN,
                Booking.id.in_(self._booked),
            )
        ).all()
        for booking_id in parked:
            driver = self._booked[booking_id]
            driver.leave_at = t + timedelta(minutes=self._rng.randint(1, scene.within_minutes))
            driver.announce_at = max(
                t, driver.leave_at - timedelta(minutes=self._rng.randint(1, 5))
            )
            self._push(driver.announce_at, Step.ANNOUNCE, driver.n)
            self._push(driver.leave_at, Step.LEAVE, driver.n)
        self._say(
            None,
            "lecture_end",
            ka=f"ლექცია დასრულდა: {len(parked)} მანქანა {scene.within_minutes} წუთში ტოვებს "
            f"სექციას {scene.zone}.",
            en=f"A lecture ended: {len(parked)} cars leave section {scene.zone} within "
            f"{scene.within_minutes} minutes.",
        )

    # --- measuring ---

    def _sample(self, session: Session, t: datetime) -> None:
        session.commit()  # the source reads with its own connection
        snapshot = self.source.get_current_occupancy(t)
        self.metrics.sample(snapshot, self.settings.zone_load_limit)
        ids = list(self._booked)
        if not ids:
            return
        no_shows = set(
            session.scalars(
                select(Booking.id).where(
                    Booking.id.in_(ids), Booking.status == BookingStatus.NO_SHOW
                )
            )
        )
        penalty = (
            abs(points(knowledge_base().rules["no_show"].conclusion.atom))
            if ("no_show" in knowledge_base().rules)
            else 0
        )
        for booking_id in sorted(no_shows - self._no_shows):
            name = self._user(session, self._booked[booking_id]).full_name
            self._say(
                "knowledge",
                "no_show",
                ka=f"{name} არ მოვიდა: ცოდნის ბაზა {penalty} ქულას აკლებს (წესი no_show).",
                en=f"{name} did not come: the knowledge base takes {penalty} points "
                "(rule no_show).",
            )
        self._no_shows = no_shows
        self.metrics.no_shows = len(no_shows)
        paid = session.execute(
            select(Payment.status, func.sum(Payment.amount))
            .where(Payment.booking_id.in_(ids))
            .group_by(Payment.status)
        ).all()
        self.metrics.revenue = sum(
            (
                amount if status == PaymentStatus.SIMULATED_PAID else -amount
                for status, amount in paid
            ),
            Decimal(0),
        )
        self._judge_forecast(session, t)

    def _judge_forecast(self, session: Session, t: datetime) -> None:
        """The regression forecast of this hour against what happened; nothing if untrained."""
        hour = t.replace(minute=0, second=0, microsecond=0)
        if hour not in self._forecast:
            self._forecast.update(forecast_loads(session, [hour]) or {hour: {}})
        predicted = self._forecast[hour]
        pairs = [(predicted[z.code], z.load) for z in self.metrics.zones if z.code in predicted]
        if not pairs:
            return
        errors = [abs(p - a) for p, a in pairs]
        self.metrics.prediction_error += sum(errors)
        self.metrics.prediction_samples += len(errors)
        if t.minute >= 30 and hour not in self._judged_hours:
            self._judged_hours.add(hour)
            mean = round(100 * sum(errors) / len(errors))
            self._say(
                "machine_learning",
                "forecast",
                ka=f"რეგრესიის პროგნოზი {hour:%H}:00-სთვის სექციების დატვირთვაში საშუალოდ "
                f"{mean} პროცენტული პუნქტით ცდება.",
                en=f"The regression forecast for {hour:%H}:00 is off by {mean} percentage "
                "points per section on average.",
            )

    # --- what the panel shows ---

    def progress(self) -> float:
        return min(1.0, (self.now - self.start) / (self.end - self.start))

    def summary(self) -> dict:
        return {
            "scenario": self.scenario.key,
            "policy": self.policy.value,
            "now": self.now.isoformat(),
            "progress": round(self.progress(), 3),
            "drivers": len(self.drivers),
            **self.metrics.summary(self.now),
        }
