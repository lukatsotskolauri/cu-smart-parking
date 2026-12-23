"""Runs the parking assistant of ``app.ai.agent`` for one driver: perceive, decide, act.

Perceive: the occupancy now, the regression forecast, the schedule with the cancellations of the
university timetable, the live bookings, the trust score and the notifications. Decide: the
agent, with the modules of the areas as its tools. Act: the recommendations; the driver taps one,
and the usual endpoint carries it out.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.agent import (
    Held,
    Need,
    Notice,
    ParkingAssistant,
    Percepts,
    Permission,
    Recommendation,
    SpotPick,
    ZoneAdvice,
)
from app.ai.knowledge import TrustFacts, new_trust_score
from app.ai.knowledge.parking import decide_booking
from app.core.clock import TBILISI, VirtualClock
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.datasources import DataSource
from app.models import (
    LIVE_STATUSES,
    Booking,
    BookingStatus,
    EventType,
    Notification,
    NotificationType,
    Spot,
    SpotType,
    User,
)
from app.services import ml_store, schedule
from app.services.bookings import BookingService
from app.services.forecast import predict_hours
from app.services.ml_data import HourlyData, load_calendar, load_zones
from app.services.predictions import MAX_AHEAD, Predictor, spot_chance, spot_histories
from app.services.rules import bookable_types, booking_facts, is_peak
from app.services.spot_search import best_spot, campus_load, zone_loads
from app.services.zone_choice import recent_arrivals, recommend_zone, zone_options

#: Minimax looks this many turns ahead, both sides together.
MINIMAX_DEPTH = 3
FORECAST_MODEL = "boosting"


class ModuleTools:
    """The tools of the agent: the modules of the areas, on the database of the app."""

    def __init__(
        self,
        session: Session,
        source: DataSource,
        clock: VirtualClock,
        settings: Settings,
        predictor: Predictor,
        user: User,
        now: datetime,
    ) -> None:
        self.session, self.source, self.settings = session, source, settings
        self.predictor, self.user, self.now = predictor, user, now
        self.bookings = BookingService(session, source, clock, settings)
        self.types = bookable_types(user)
        self._arrivals: int | None = None

    def is_peak(self, start: datetime, end: datetime) -> bool:
        return is_peak(start, end, self.settings)

    def safest_zone(self, start: datetime, end: datetime) -> ZoneAdvice | None:
        try:
            options = zone_options(self.session, self.source, self.types, None, start, end - start)
        except AppError:
            return None
        if self._arrivals is None:  # the same for every plan of this turn
            self._arrivals = recent_arrivals(self.source, self.now)
        advice = recommend_zone(options, self._arrivals, MINIMAX_DEPTH)
        best = advice.zones[0]
        return ZoneAdvice(best.code, best.risk)

    def best_spot(
        self, start: datetime, end: datetime, zone: str | None, loads: dict[str, float] | None
    ) -> SpotPick | None:
        # A charger or a dearer VIP spot only if nothing else is free.
        for types in (self.types - {SpotType.EV, SpotType.VIP}, self.types):
            try:
                found = best_spot(
                    self.session,
                    self.source,
                    types,
                    start,
                    end,
                    congestion_weight=self.settings.search_congestion_weight,
                    walking_weight=self.settings.search_walking_weight,
                    zone=zone,
                    zone_load=loads,
                    observed_at=self.now,
                )
            except AppError as error:
                if error.key != ErrorKey.NO_MATCHING_SPOT:
                    raise
                continue
            return SpotPick(
                found.spot_id,
                found.spot_code,
                found.zone_code,
                found.spot_type.value,
                found.walk_m,
                found.distance_m,
            )
        return None

    def can_book(self, spot_type: str, start: datetime, end: datetime) -> Permission:
        facts = booking_facts(
            self.session, self.user, SpotType(spot_type), start, end, self.now, self.settings
        )
        decision, refused = decide_booking(facts)
        if refused is None:
            return Permission(True, decision.explanation)
        return Permission(False, decision.explanation, str(refused.key), refused.params)

    def chance_free(self, spot_id: int, at: datetime) -> float | None:
        at = max(at, self.now)  # a booking for "now" starts at the full minute
        if at > self.now + MAX_AHEAD:
            return None
        spot_type = self.session.get_one(Spot, spot_id).type
        self.session.commit()  # training may take a while
        _, models = self.predictor.models(self.now)
        (history,) = spot_histories(self.session, self.now.date(), [spot_id])
        found = spot_chance(
            models,
            history,
            self.now,
            at,
            grace=timedelta(minutes=self.settings.no_show_grace_minutes),
            user_id=self.user.id,
            spot_type=spot_type,
            allowed_types=self.types,
        )
        return found.probability

    def no_show_points(self, booking: Held) -> int:
        grace = self.settings.no_show_grace_minutes
        facts = TrustFacts(
            event=EventType.NO_SHOW,
            at=booking.check_in_deadline or booking.start + timedelta(minutes=grace),
            start=booking.start,
            created_at=booking.created_at,
            grace_minutes=grace,
        )
        return new_trust_score(self.user.trust_score, facts) - self.user.trust_score

    def price(self, spot_type: str, start: datetime, end: datetime) -> Decimal:
        return self.bookings.quote(SpotType(spot_type), start, end).total.quantize(Decimal("0.01"))


# --- perceive ---


def forecast_loads(session: Session, hours: list[datetime]) -> dict[datetime, dict[str, float]]:
    """The regression forecast of the share of taken spots per section; empty if not trained."""
    if not hours:
        return {}
    try:
        trained = ml_store.load()
    except AppError:
        return {}
    hours = sorted(set(hours))
    data = HourlyData(
        zones=load_zones(session),
        hours=hours,
        calendars=load_calendar(session, hours),
        # Unknown: only the features of these hours are used.
        occupancy=defaultdict(float),
        revenue={},
    )
    predicted = predict_hours(trained.regression["occupancy"][FORECAST_MODEL], data, hours)
    found: dict[datetime, dict[str, float]] = {hour: {} for hour in hours}
    for (zone, hour), value in predicted.items():
        found[hour][zone] = min(1.0, max(0.0, value))
    return found


def live_bookings(session: Session, user_id: int) -> list[Held]:
    rows = session.execute(
        select(Booking, Spot.code, Spot.type)
        .join(Spot, Spot.id == Booking.spot_id)
        .where(Booking.user_id == user_id, Booking.status.in_(LIVE_STATUSES))
        .order_by(func.lower(Booking.period))
    )
    return [
        Held(
            booking_id=b.id,
            spot_id=b.spot_id,
            spot_code=code,
            spot_type=spot_type.value,
            start=b.period.lower.astimezone(TBILISI),
            end=b.period.upper.astimezone(TBILISI),
            checked_in=b.status == BookingStatus.CHECKED_IN,
            check_in_deadline=b.check_in_deadline,
            created_at=b.created_at,
        )
        for b, code, spot_type in rows
    ]


def cancelled_notices(session: Session, user_id: int) -> list[Notice]:
    """Bookings still waiting whose lecture was cancelled."""
    rows = session.scalars(
        select(Notification)
        .join(Booking, Booking.id == Notification.booking_id)
        .where(
            Notification.user_id == user_id,
            Notification.type == NotificationType.LECTURE_CANCELLED,
            Booking.status == BookingStatus.BOOKED,
        )
        .order_by(Notification.created_at.desc(), Notification.id.desc())
    )
    seen, found = set(), []
    for n in rows:
        if n.booking_id not in seen:
            seen.add(n.booking_id)
            found.append(
                Notice(n.booking_id, n.meta.get("title", ""), date.fromisoformat(n.meta["day"]))
            )
    return found


def perceive(
    session: Session,
    source: DataSource,
    user: User,
    now: datetime,
    settings: Settings,
    limit: int,
) -> Percepts:
    snapshot = source.get_current_occupancy(now)
    _, windows = schedule.upcoming(session, source, user, now, settings)
    needs = [
        Need(w.day, w.start, w.end, tuple(lec.title for lec in w.lectures))
        for w in windows
        if schedule.needs_booking(session, user.id, w, now)
    ]
    starts = [n.start.replace(minute=0, second=0, microsecond=0) for n in needs[:limit]]
    return Percepts(
        now=now,
        campus_load=campus_load(snapshot),
        zone_load=zone_loads(snapshot),
        forecast=forecast_loads(session, starts),
        needs=tuple(needs),
        bookings=tuple(live_bookings(session, user.id)),
        trust_score=user.trust_score,
        notices=tuple(cancelled_notices(session, user.id)),
    )


# --- decide and act ---


@dataclass(frozen=True)
class Advice:
    percepts: Percepts
    recommendations: list[Recommendation]


def advise(
    session: Session,
    source: DataSource,
    clock: VirtualClock,
    settings: Settings,
    predictor: Predictor,
    user: User,
) -> Advice:
    """One turn of the loop. Nothing is booked: the driver confirms a recommendation."""
    now = clock.now()
    limit = settings.agent_max_recommendations
    percepts = perceive(session, source, user, now, settings, limit)
    tools = ModuleTools(session, source, clock, settings, predictor, user, now)
    return Advice(percepts, ParkingAssistant(tools, limit).decide(percepts))


def plan_needs(
    session: Session,
    source: DataSource,
    clock: VirtualClock,
    settings: Settings,
    predictor: Predictor,
    user: User,
    needs: list[Need],
) -> list[Recommendation]:
    """A booking for each of these lecture days, as the agent would plan it."""
    now = clock.now()
    starts = [n.start.replace(minute=0, second=0, microsecond=0) for n in needs]
    percepts = Percepts(
        now=now,
        campus_load=0.0,
        zone_load={},
        forecast=forecast_loads(session, starts),
        needs=tuple(needs),
        bookings=(),
        trust_score=user.trust_score,
        notices=(),
    )
    tools = ModuleTools(session, source, clock, settings, predictor, user, now)
    agent = ParkingAssistant(tools, len(needs) or 1)
    return [agent.plan_need(need, percepts) for need in needs]
