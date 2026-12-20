from abc import ABC, abstractmethod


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
