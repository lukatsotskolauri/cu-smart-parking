"""Both policies on the same scenario and the same drivers, without leaving a trace.

Each run gets its own connection and a transaction that is rolled back at the end; commits
inside only release savepoints. A live run that was not reset is undone inside the
transaction first, so both start from the seed state.
"""

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import Engine as DbEngine
from sqlalchemy.orm import sessionmaker

from app.core.clock import VirtualClock
from app.core.config import Settings
from app.datasources import DataSource
from app.models import AppSetting
from app.simulation.engine import Engine, Policy
from app.simulation.runner import SNAPSHOT_KEY, Snapshot
from app.simulation.scenarios import SCENARIOS

logger = logging.getLogger(__name__)

#: Simulated minutes per step, between two progress reports.
CHUNK = 15


def run_policy(
    db: DbEngine,
    source: DataSource,
    scenario: str,
    policy: Policy,
    settings: Settings,
    seed: int = 1,
    progress: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    with db.connect() as connection:
        transaction = connection.begin()
        try:
            factory = sessionmaker(
                bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
            )
            with factory() as session:
                stored = session.get(AppSetting, SNAPSHOT_KEY)
                if stored is not None:
                    Snapshot.from_json(stored.value).restore(session)
                    session.commit()
            engine = Engine(
                SCENARIOS[scenario],
                policy,
                session_factory=factory,
                source=source.within(factory),
                clock=VirtualClock(speed=0),
                settings=settings,
                seed=seed,
            )
            engine.setup()
            while not engine.finished:
                engine.advance(CHUNK)
                if progress:
                    progress(engine.progress())
            return engine.summary()
        finally:
            transaction.rollback()


@dataclass
class Comparison:
    scenario: str
    started_at: datetime
    status: str = "running"
    progress: float = 0.0
    results: dict[str, dict[str, Any]] = field(default_factory=dict)
    error: str | None = None


class Comparisons:
    """One comparison at a time, in a thread of its own."""

    def __init__(self, db: DbEngine, source: DataSource, settings: Settings) -> None:
        self.db = db
        self.source = source
        self.settings = settings
        self.current: Comparison | None = None
        self._lock = threading.Lock()

    def running(self) -> bool:
        return self.current is not None and self.current.status == "running"

    def start(self, scenario: str, now: datetime) -> Comparison:
        with self._lock:
            if self.running():
                assert self.current is not None
                return self.current
            self.current = comparison = Comparison(scenario, now)
        threading.Thread(target=self._run, args=(comparison,), daemon=True).start()
        return comparison

    def _run(self, comparison: Comparison) -> None:
        """Both policies at once, each on a connection of its own."""
        shares = dict.fromkeys(Policy, 0.0)

        def run(policy: Policy) -> dict[str, Any]:
            def report(share: float) -> None:
                shares[policy] = share
                comparison.progress = round(min(shares.values()), 3)  # the slower one

            return run_policy(
                self.db, self.source, comparison.scenario, policy, self.settings, progress=report
            )

        try:
            with ThreadPoolExecutor(max_workers=len(Policy)) as pool:
                results = dict(zip(Policy, pool.map(run, Policy), strict=True))
            comparison.results = {p.value: r for p, r in results.items()}
            comparison.progress = 1.0
            comparison.status = "done"
        except Exception as error:  # shown in the panel; the server keeps running
            logger.exception("Simulation comparison failed")
            comparison.status = "failed"
            comparison.error = type(error).__name__
