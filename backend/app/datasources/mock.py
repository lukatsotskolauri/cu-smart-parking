from app.datasources.base import DataSource


class MockDataSource(DataSource):
    """Synthetic data source used during the mock phase."""

    name = "mock"

    def __init__(self, seed: int = 42) -> None:
        self.seed = seed

    def is_available(self) -> bool:
        return True
