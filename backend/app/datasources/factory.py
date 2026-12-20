from functools import lru_cache

from app.core.config import get_settings
from app.datasources.base import DataSource


def build_data_source(kind: str) -> DataSource:
    if kind == "mock":
        from app.datasources.mock import MockDataSource

        return MockDataSource()
    raise ValueError(f"Unknown data source: {kind!r}")


@lru_cache
def get_data_source() -> DataSource:
    """FastAPI dependency returning the configured data source."""
    return build_data_source(get_settings().data_source)
