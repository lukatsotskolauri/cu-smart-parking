"""What the simulation panel shows, and what the comparison of the two policies compares."""

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from app.datasources import OccupancySnapshot, SpotStatus


@dataclass
class ZoneLoad:
    code: str
    total: int
    free: int
    booked: int
    occupied: int

    @property
    def load(self) -> float:
        return (self.booked + self.occupied) / self.total if self.total else 1.0


@dataclass
class Metrics:
    requests: int = 0
    booked: int = 0
    #: The knowledge base said no.
    refused: int = 0
    #: No spot was free for the whole time.
    no_spot: int = 0
    check_ins: int = 0
    on_time: int = 0
    no_shows: int = 0
    check_outs: int = 0
    drive_m: float = 0.0
    walk_m: float = 0.0
    revenue: Decimal = Decimal(0)
    zones: list[ZoneLoad] = field(default_factory=list)
    #: Moments of a booking, for bookings per minute.
    booked_at: deque[datetime] = field(default_factory=lambda: deque(maxlen=500))
    #: Samples with a section above the load limit, of all samples (each sample: all sections).
    balance_breaks: int = 0
    balance_samples: int = 0
    max_load_sum: float = 0.0
    load_samples: int = 0
    prediction_error: float = 0.0
    prediction_samples: int = 0

    def sample(self, snapshot: OccupancySnapshot, limit: float) -> None:
        by_zone: dict[str, ZoneLoad] = {}
        for spot in snapshot.spots:
            zone = by_zone.setdefault(spot.zone_code, ZoneLoad(spot.zone_code, 0, 0, 0, 0))
            zone.total += 1
            if spot.status == SpotStatus.FREE:
                zone.free += 1
            elif spot.status == SpotStatus.BOOKED:
                zone.booked += 1
            else:
                zone.occupied += 1
        self.zones = sorted(by_zone.values(), key=lambda z: z.code)
        loads = [z.load for z in self.zones if z.total]
        if not loads:
            return
        self.max_load_sum += max(loads)
        self.load_samples += 1
        self.balance_samples += 1
        # A full lot is no imbalance: only a section above the limit while another has room.
        self.balance_breaks += max(loads) > limit + 1e-9 and min(loads) < limit

    def per_minute(self, now: datetime, window_minutes: int = 15) -> float:
        recent = [t for t in self.booked_at if (now - t).total_seconds() <= window_minutes * 60]
        return len(recent) / window_minutes

    def summary(self, now: datetime) -> dict:
        def share(part: int | float, whole: int | float) -> float | None:
            return round(part / whole, 3) if whole else None

        return {
            "requests": self.requests,
            "booked": self.booked,
            "refused": self.refused,
            "no_spot": self.no_spot,
            "check_ins": self.check_ins,
            "on_time": share(self.on_time, self.check_ins),
            "no_shows": self.no_shows,
            "check_outs": self.check_outs,
            "bookings_per_minute": round(self.per_minute(now), 2),
            "avg_drive_m": round(self.drive_m / self.booked, 1) if self.booked else None,
            "avg_walk_m": round(self.walk_m / self.booked, 1) if self.booked else None,
            "revenue": f"{self.revenue:.2f}",
            "balance_score": share(
                self.balance_samples - self.balance_breaks, self.balance_samples
            ),
            "avg_max_load": share(self.max_load_sum, self.load_samples),
            "prediction_accuracy": round(1 - self.prediction_error / self.prediction_samples, 3)
            if self.prediction_samples
            else None,
            "zones": [
                {
                    "code": z.code,
                    "total": z.total,
                    "free": z.free,
                    "booked": z.booked,
                    "occupied": z.occupied,
                    "load": round(z.load, 3),
                }
                for z in self.zones
            ],
        }
