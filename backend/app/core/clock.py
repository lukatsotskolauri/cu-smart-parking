"""Virtual clock.

All time-dependent code must ask a Clock for the current time instead of calling
``datetime.now()`` directly, so demos can freeze, jump or fast-forward time.
This is the ONLY module allowed to read the real system clock.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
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
        self._speed = speed
        self._anchor_real = self._real()
        self._anchor_virtual = (start or self._anchor_real).astimezone(tz)

    @property
    def tz(self) -> ZoneInfo:
        return self._tz

    @property
    def speed(self) -> float:
        return self._speed

    def now(self) -> datetime:
        with self._lock:
            elapsed = self._real() - self._anchor_real
            return self._anchor_virtual + elapsed * self._speed

    def _reanchor(self, virtual: datetime) -> None:
        self._anchor_real = self._real()
        self._anchor_virtual = virtual.astimezone(self._tz)

    def set_time(self, when: datetime) -> None:
        if when.tzinfo is None:
            raise ValueError("set_time requires a timezone-aware datetime")
        with self._lock:
            self._reanchor(when)

    def advance(self, delta: timedelta) -> datetime:
        current = self.now()
        with self._lock:
            self._reanchor(current + delta)
        return current + delta

    def set_speed(self, speed: float) -> None:
        if speed < 0:
            raise ValueError("speed must be >= 0")
        current = self.now()
        with self._lock:
            self._reanchor(current)
            self._speed = speed

    def reset(self) -> None:
        with self._lock:
            self._speed = 1.0
            self._reanchor(self._real())


_clock = VirtualClock()


def get_clock() -> VirtualClock:
    """FastAPI dependency / global accessor for the application clock."""
    return _clock
