from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Any

from app.models import SpotType


class SpotStatus(StrEnum):
    """What a driver sees on the map; maps one-to-one to the UI status colors."""

    FREE = "free"
    BOOKED = "booked"
    OCCUPIED = "occupied"
    #: Still occupied, but the driver announced that they are leaving.
    LEAVING_SOON = "leaving_soon"


#: Drivers in the history left about this long after pressing "leaving soon".
USUAL_NOTICE = timedelta(minutes=15)


def leaving_time(announced_at: datetime, meta: dict[str, Any]) -> datetime:
    """When a driver who pressed "leaving soon" wants to be gone."""
    stated = meta.get("leaving_at")
    return datetime.fromisoformat(stated) if stated else announced_at + USUAL_NOTICE


@dataclass(frozen=True)
class SpotState:
    spot_id: int
    code: str
    zone_code: str
    type: SpotType
    status: SpotStatus
    #: Only while ``status`` is LEAVING_SOON.
    leaving_at: datetime | None = None


@dataclass(frozen=True)
class TimetableLecture:
    """A weekly lecture of the university timetable."""

    #: 0 = Monday ... 6 = Sunday.
    weekday: int
    start_time: time
    end_time: time
    title: str


@dataclass(frozen=True)
class OccupancySnapshot:
    """State of every active spot at one moment."""

    at: datetime
    spots: tuple[SpotState, ...]

    @property
    def counts(self) -> dict[SpotStatus, int]:
        counter = Counter(s.status for s in self.spots)
        return {status: counter[status] for status in SpotStatus}

    @property
    def cars_parked(self) -> int:
        """Spots with a car on them, including those about to leave."""
        counts = self.counts
        return counts[SpotStatus.OCCUPIED] + counts[SpotStatus.LEAVING_SOON]


class DataSource(ABC):
    """Abstract source of external data (sensors, cameras, timetable, ...).

    Concrete adapters: MockDataSource now; real sensor/camera/timetable adapters later.
    Domain-specific methods will be added here as features are implemented.
    """

    #: Short identifier, e.g. "mock", "sensors".
    name: str

    @abstractmethod
    def is_available(self) -> bool:
        """Whether the underlying source can currently serve data."""

    def within(self, session_factory: Any) -> "DataSource":
        """The same source reading through these sessions, e.g. in a transaction that is
        rolled back (the simulator's comparison). Sources without a database return
        themselves."""
        return self

    def get_demo_start(self) -> datetime | None:
        """Where the virtual clock should start in dev mode; None means the real time."""
        return None

    def find_available_spots(
        self, spot_ids: Collection[int], start: datetime, end: datetime
    ) -> set[int]:
        """The spots that no car outside the app's live bookings needs in [start, end).

        Live bookings are guarded by the database constraint. Sources that cannot look ahead
        keep this default.
        """
        return set(spot_ids)

    def is_spot_available(self, spot_id: int, start: datetime, end: datetime) -> bool:
        return spot_id in self.find_available_spots([spot_id], start, end)

    @abstractmethod
    def get_current_occupancy(self, at: datetime) -> OccupancySnapshot:
        """State of every active spot at ``at`` (timezone-aware), usually ``clock.now()``."""

    # --- the university timetable ---

    def get_timetable(self, user_id: int) -> list[TimetableLecture]:
        """The weekly lectures the university has for this user; empty without a timetable."""
        return []

    def get_cancellations(
        self, lecture_ids: Collection[int], first: date, last: date
    ) -> dict[int, set[date]]:
        """Lecture id -> its cancelled days in [first, last]. A real adapter matches the
        driver's lectures with its courses; without a timetable nothing is cancelled."""
        return {}

    def set_cancelled(self, lecture_id: int, day: date, cancelled: bool) -> bool:
        """Cancel a lecture on one day, or take that back: only for demos. False if the
        lecture does not exist or the source cannot do it."""
        return False
