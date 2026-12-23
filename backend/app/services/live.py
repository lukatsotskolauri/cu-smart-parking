"""Live spot statuses for the map.

One loop per process reads the occupancy a few times per second while somebody is watching, and
every listener receives what changed since its last message. Comparing snapshots, instead of
announcing changes where they are made, also covers simulated cars, background jobs, other
server processes and jumps of the demo clock.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache

from app.core.clock import VirtualClock, get_clock
from app.core.config import get_settings
from app.datasources import DataSource, OccupancySnapshot, SpotStatus, get_data_source

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class OccupancyUpdate:
    at: datetime
    #: New status by spot id. The first update of a listener contains every spot.
    changes: dict[int, SpotStatus]
    #: When the car is expected to leave, for every spot in ``changes`` that is leaving soon.
    leaving: dict[int, datetime] = field(default_factory=dict)


class OccupancyFeed:
    def __init__(
        self, source: DataSource, clock: VirtualClock, *, interval: float, heartbeat: float
    ) -> None:
        self._source = source
        self._clock = clock
        self._interval = interval
        self._heartbeat = heartbeat
        self._listeners: set[asyncio.Event] = set()
        self._latest: OccupancySnapshot | None = None
        self._task: asyncio.Task[None] | None = None

    async def updates(self) -> AsyncIterator[OccupancyUpdate]:
        """Yield all statuses, then the changes; an empty update is a sign of life.

        While the source fails nothing is sent at all, so clients can notice the outage.
        A slow listener skips intermediate states instead of building up a queue.
        """
        fresh = asyncio.Event()
        if self._latest is not None:
            fresh.set()
        self._listeners.add(fresh)
        if self._task is None:
            self._task = asyncio.create_task(self._poll())
        known: dict[int, tuple[SpotStatus, datetime | None]] = {}
        sent_at: float | None = None
        try:
            while True:
                await fresh.wait()
                fresh.clear()
                snapshot = self._latest
                if snapshot is None:
                    continue
                changed = [
                    s for s in snapshot.spots if known.get(s.spot_id) != (s.status, s.leaving_at)
                ]
                now = time.monotonic()
                if changed or sent_at is None or now - sent_at >= self._heartbeat:
                    known |= {s.spot_id: (s.status, s.leaving_at) for s in changed}
                    sent_at = now
                    yield OccupancyUpdate(
                        snapshot.at,
                        {s.spot_id: s.status for s in changed},
                        {s.spot_id: s.leaving_at for s in changed if s.leaving_at},
                    )
        finally:
            self._listeners.discard(fresh)
            if not self._listeners and self._task is not None:
                self._task.cancel()
                self._task = None
                self._latest = None

    async def _poll(self) -> None:
        failing = False
        while True:
            try:
                self._latest = await asyncio.to_thread(
                    self._source.get_current_occupancy, self._clock.now()
                )
                failing = False
                for fresh in self._listeners:
                    fresh.set()
            except Exception:
                if not failing:  # log an outage once, not on every round
                    logger.exception("Live occupancy failed; retrying")
                failing = True
            await asyncio.sleep(self._interval)


@lru_cache
def get_occupancy_feed() -> OccupancyFeed:
    """FastAPI dependency: the feed shared by all connections of this process."""
    settings = get_settings()
    return OccupancyFeed(
        get_data_source(),
        get_clock(),
        interval=settings.live_interval_seconds,
        heartbeat=settings.live_heartbeat_seconds,
    )
