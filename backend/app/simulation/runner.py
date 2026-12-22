"""The live run on the app's clock, and the reset to the state before the first run.

Before a run, ``Snapshot.take`` remembers the highest ids of the tables a run adds to, and the
values a run may change in rows that were there: trust scores, spots, live bookings and the
clock. It is kept in ``app_settings`` too, so a reset still works after a restart. ``reset``
deletes what came later and puts the values back.
"""

import asyncio
import logging
import threading
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import VirtualClock
from app.core.config import Settings
from app.core.errors import AppError, ErrorKey
from app.datasources import DataSource
from app.models import (
    LIVE_STATUSES,
    AppSetting,
    AuditEntry,
    Booking,
    BookingStatus,
    CheckInMethod,
    Event,
    Notification,
    Payment,
    Spot,
    SpotType,
    User,
)
from app.services import jobs
from app.simulation.engine import Engine, Policy
from app.simulation.scenarios import SCENARIOS

logger = logging.getLogger(__name__)

SNAPSHOT_KEY = "simulation"
#: Simulated minutes per real second.
MIN_SPEED, MAX_SPEED, DEFAULT_SPEED = 0.5, 10.0, 2.0
#: The tables a run adds rows to, children first, so the deletes respect the foreign keys.
TABLES = (Notification, Payment, Event, AuditEntry, Booking, User)
#: What a run may change in a booking that was live before it.
BOOKING_FIELDS = (
    "status",
    "checked_in_at",
    "checked_out_at",
    "check_in_method",
    "reminder_sent_at",
    "arrival_delta_minutes",
    "departure_delta_minutes",
    "final_cost",
    "cost_breakdown",
)
TIMES = {"checked_in_at", "checked_out_at", "reminder_sent_at"}


class Status(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    FINISHED = "finished"


def _encode(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, StrEnum):
        return value.value
    return value


def _decode(field: str, value: Any) -> Any:
    if value is None:
        return None
    if field in TIMES:
        return datetime.fromisoformat(value)
    if field == "final_cost":
        return Decimal(value)
    if field == "status":
        return BookingStatus(value)
    if field == "check_in_method":
        return CheckInMethod(value)
    return value


@dataclass
class Snapshot:
    max_ids: dict[str, int]
    trust: dict[int, int]
    spots: dict[int, tuple[bool, str]]
    bookings: dict[int, dict[str, Any]]
    clock_at: datetime
    clock_speed: float

    @classmethod
    def take(cls, session: Session, clock: VirtualClock) -> "Snapshot":
        max_ids = {
            t.__tablename__: session.scalar(select(func.coalesce(func.max(t.id), 0)))
            for t in TABLES
        }
        live = session.scalars(select(Booking).where(Booking.status.in_(LIVE_STATUSES)))
        return cls(
            max_ids=max_ids,
            trust=dict(session.execute(select(User.id, User.trust_score)).all()),
            spots={
                spot_id: (active, kind.value)
                for spot_id, active, kind in session.execute(
                    select(Spot.id, Spot.is_active, Spot.type)
                )
            },
            bookings={b.id: {f: _encode(getattr(b, f)) for f in BOOKING_FIELDS} for b in live},
            clock_at=clock.now(),
            clock_speed=clock.speed,
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "max_ids": self.max_ids,
            "trust": {str(k): v for k, v in self.trust.items()},
            "spots": {str(k): list(v) for k, v in self.spots.items()},
            "bookings": {str(k): v for k, v in self.bookings.items()},
            "clock_at": self.clock_at.isoformat(),
            "clock_speed": self.clock_speed,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> "Snapshot":
        return cls(
            max_ids=data["max_ids"],
            trust={int(k): v for k, v in data["trust"].items()},
            spots={int(k): (v[0], v[1]) for k, v in data["spots"].items()},
            bookings={int(k): v for k, v in data["bookings"].items()},
            clock_at=datetime.fromisoformat(data["clock_at"]),
            clock_speed=data["clock_speed"],
        )

    def restore(self, session: Session) -> None:
        """Delete what the run added and put back what it changed; the caller commits."""
        new_users = select(User.id).where(User.id > self.max_ids["users"]).scalar_subquery()
        new_bookings = (
            select(Booking.id)
            .where(or_(Booking.id > self.max_ids["bookings"], Booking.user_id.in_(new_users)))
            .scalar_subquery()
        )
        session.execute(
            delete(Notification).where(
                or_(
                    Notification.id > self.max_ids["notifications"],
                    Notification.user_id.in_(new_users),
                )
            )
        )
        session.execute(
            delete(Payment).where(
                or_(Payment.id > self.max_ids["payments"], Payment.booking_id.in_(new_bookings))
            )
        )
        session.execute(delete(Event).where(Event.id > self.max_ids["events"]))
        session.execute(
            delete(AuditEntry).where(
                or_(
                    AuditEntry.id > self.max_ids["audit_log"],
                    AuditEntry.booking_id.in_(new_bookings),
                    AuditEntry.user_id.in_(new_users),
                )
            )
        )
        session.execute(
            delete(Booking).where(
                or_(Booking.id > self.max_ids["bookings"], Booking.user_id.in_(new_users))
            )
        )
        session.execute(delete(User).where(User.id > self.max_ids["users"]))
        for user_id, score in self.trust.items():
            session.execute(update(User).where(User.id == user_id).values(trust_score=score))
        for spot_id, (active, kind) in self.spots.items():
            session.execute(
                update(Spot).where(Spot.id == spot_id).values(is_active=active, type=SpotType(kind))
            )
        for booking_id, values in self.bookings.items():
            session.execute(
                update(Booking)
                .where(Booking.id == booking_id)
                .values(**{f: _decode(f, v) for f, v in values.items()})
            )


class Runner:
    """One live run at a time; the API keeps one of these."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        source: DataSource,
        clock: VirtualClock,
        settings: Settings,
        *,
        background: bool = True,
    ) -> None:
        """``background``: advance by itself once a second; tests call ``step`` instead."""
        self.background = background
        self.factory = session_factory
        self.source = source
        self.clock = clock
        self.settings = settings
        self.engine: Engine | None = None
        #: Counts the runs, so the panel sees when the log starts again.
        self.run = 0
        self.status = Status.IDLE
        self.speed = DEFAULT_SPEED
        self._lock = threading.RLock()
        self._task: asyncio.Task | None = None

    # --- the snapshot ---

    def _stored(self, session: Session) -> Snapshot | None:
        row = session.get(AppSetting, SNAPSHOT_KEY)
        return Snapshot.from_json(row.value) if row else None

    def has_snapshot(self) -> bool:
        with self.factory() as session:
            return self._stored(session) is not None

    def _keep_snapshot(self, session: Session) -> None:
        if self._stored(session) is not None:
            return  # an earlier run was not reset: keep the state from before it
        snapshot = Snapshot.take(session, self.clock)
        session.add(
            AppSetting(key=SNAPSHOT_KEY, value=snapshot.to_json(), updated_at=snapshot.clock_at)
        )
        session.commit()

    # --- controls ---

    def start(self, scenario: str, speed: float, policy: Policy) -> None:
        if scenario not in SCENARIOS:
            raise AppError(422, ErrorKey.VALIDATION, fields="scenario")
        speed = min(MAX_SPEED, max(MIN_SPEED, speed))
        with self._lock:
            self.speed = speed
            same = (
                self.engine is not None
                and self.engine.scenario.key == scenario
                and self.engine.policy == policy
                and not self.engine.finished
            )
            if not same:
                if self.engine is not None or self.has_snapshot():
                    self._reset()
                with self.factory() as session:
                    self._keep_snapshot(session)
                jobs.held.set()
                self.clock.set_speed(0)
                self.run += 1
                self.engine = Engine(
                    SCENARIOS[scenario],
                    policy,
                    session_factory=self.factory,
                    source=self.source,
                    clock=self.clock,
                    settings=self.settings,
                )
                self.engine.setup()
            jobs.held.set()
            self.clock.set_speed(0)
            self.status = Status.RUNNING
        if not self.background:
            return
        loop = asyncio.get_running_loop()
        if self._task is None or self._task.done():
            self._task = loop.create_task(self._loop())

    def pause(self) -> None:
        with self._lock:
            if self.status == Status.RUNNING:
                self.status = Status.PAUSED

    def reset(self) -> None:
        with self._lock:
            self._reset()

    def _reset(self) -> None:
        self.status = Status.IDLE
        self.engine = None
        with self.factory() as session:
            snapshot = self._stored(session)
            if snapshot is not None:
                snapshot.restore(session)
                session.execute(delete(AppSetting).where(AppSetting.key == SNAPSHOT_KEY))
                session.commit()
                self.clock.set(snapshot.clock_at)
                self.clock.set_speed(snapshot.clock_speed)
        jobs.held.clear()

    def busy(self) -> bool:
        """A run is in the database: the comparison has to undo it first."""
        return self.engine is not None or self.has_snapshot()

    # --- the loop ---

    def step(self) -> None:
        """One real second: ``speed`` simulated minutes."""
        with self._lock:
            engine = self.engine
            if engine is None or self.status != Status.RUNNING:
                return
            self._carry += self.speed
            minutes, self._carry = int(self._carry), self._carry - int(self._carry)
            if minutes:
                engine.advance(minutes)
            if engine.finished:
                self.status = Status.FINISHED

    _carry = 0.0

    async def _loop(self) -> None:
        while True:
            with self._lock:
                if self.status != Status.RUNNING:
                    return
            started = asyncio.get_running_loop().time()
            try:
                await asyncio.to_thread(self.step)
            except Exception:
                logger.exception("Simulation step failed; pausing")
                self.pause()
                return
            spent = asyncio.get_running_loop().time() - started
            await asyncio.sleep(max(0.05, 1.0 - spent))

    # --- what the panel shows ---

    def state(self, since: int = 0) -> dict[str, Any]:
        with self._lock:
            engine = self.engine
            log = [e for e in engine.log if e.seq > since] if engine else []
            return {
                "run": self.run,
                "status": self.status.value,
                "speed": self.speed,
                "scenario": engine.scenario.key if engine else None,
                "policy": engine.policy.value if engine else None,
                "metrics": engine.summary() if engine else None,
                "log": log,
                "dirty": engine is not None or self.has_snapshot(),
            }
