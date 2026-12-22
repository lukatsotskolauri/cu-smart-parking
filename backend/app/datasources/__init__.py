"""Data source layer (adapter pattern).

Application code must depend only on :class:`DataSource` and obtain an instance
via :func:`get_data_source`. Never import a concrete adapter elsewhere.
"""

from app.datasources.base import (
    DataSource,
    OccupancySnapshot,
    SpotState,
    SpotStatus,
    TimetableLecture,
    leaving_time,
)
from app.datasources.factory import get_data_source

__all__ = [
    "DataSource",
    "OccupancySnapshot",
    "SpotState",
    "SpotStatus",
    "TimetableLecture",
    "get_data_source",
    "leaving_time",
]
