"""Virtual clock.

All time-dependent code must ask a Clock for the current time instead of calling
``datetime.now()`` directly, so demos can freeze, jump or fast-forward time.
This is the ONLY module allowed to read the real system clock.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

TBILISI = ZoneInfo("Asia/Tbilisi")


class VirtualClock:
    """A clock anchored to real time with an optional offset and speed factor.

    virtual_now = anchor_virtual + (real_now - anchor_real) * speed
    A speed of 0 freezes time.
    """

    def __init__(
        self,
        tz: ZoneInfo = TBILISI,
        *,
        start: datetime | None = None,
        speed: float = 1.0,
        real_time_fn=None,
    ) -> None:
        self._tz = tz
        self._real = real_time_fn or (lambda: datetime.now(tz))
        self._lock = threading.Lock()
        self._start = start
        self._speed = speed
        self._reanchor(start or self._real())

    @property
    def tz(self) -> ZoneInfo:
        return self._tz

    @property
    def speed(self) -> float:
        return self._speed

    def _now(self) -> datetime:
        elapsed = self._real() - self._anchor_real
        return self._anchor_virtual + elapsed * self._speed

    def now(self) -> datetime:
        with self._lock:
            return self._now()

    def _reanchor(self, virtual: datetime) -> None:
        self._anchor_real = self._real()
        self._anchor_virtual = virtual.astimezone(self._tz)

    def set(self, when: datetime) -> None:
        """Jump to a moment; time keeps running from there at the current speed."""
        if when.tzinfo is None:
            raise ValueError("set requires a timezone-aware datetime")
        with self._lock:
            self._reanchor(when)

    def advance(self, minutes: float) -> datetime:
        """Move forward (or back, if negative) and return the new time."""
        with self._lock:
            self._reanchor(self._now() + timedelta(minutes=minutes))
            return self._anchor_virtual

    def set_speed(self, speed: float) -> None:
        """1 = real time, 60 = one virtual hour per real minute, 0 = frozen."""
        if speed < 0:
            raise ValueError("speed must be >= 0")
        with self._lock:
            self._reanchor(self._now())
            self._speed = speed

    def reset(self) -> None:
        """Back to ``start`` (real time if there is none) at normal speed."""
        with self._lock:
            self._speed = 1.0
            self._reanchor(self._start or self._real())


def system_now() -> datetime:
    """The real time. Only for security (token lifetimes); everything else uses the clock."""
    return datetime.now(TBILISI)


@lru_cache
def get_clock() -> VirtualClock:
    """FastAPI dependency / global accessor for the application clock.

    In dev mode it starts at the data source's demo moment, so the map is busy right away.
    """
    # Imported here because the data sources use this module.
    from app.core.config import get_settings
    from app.datasources import get_data_source

    return VirtualClock(start=get_data_source().get_demo_start() if get_settings().is_dev else None)
