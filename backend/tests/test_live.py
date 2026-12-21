"""The live feed behind /ws/occupancy."""

import asyncio
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.clock import TBILISI, VirtualClock
from app.datasources import DataSource, OccupancySnapshot, SpotState, SpotStatus
from app.datasources.mock import MockDataSource
from app.models import SpotType
from app.services.live import OccupancyFeed, get_occupancy_feed
from tests.conftest import auth, use_database

FREE, BOOKED = SpotStatus.FREE, SpotStatus.BOOKED


class FakeSource(DataSource):
    name = "fake"

    def __init__(self) -> None:
        self.statuses = {1: FREE, 2: FREE}
        self.broken = False
        self.reads = 0

    def is_available(self) -> bool:
        return True

    def get_current_occupancy(self, at: datetime) -> OccupancySnapshot:
        self.reads += 1
        if self.broken:
            raise RuntimeError("down")
        return OccupancySnapshot(
            at=at,
            spots=tuple(
                SpotState(n, f"A-{n:03d}", "A", SpotType.REGULAR, status)
                for n, status in self.statuses.items()
            ),
        )


def make_feed(source: DataSource, clock=None, heartbeat: float = 60) -> OccupancyFeed:
    clock = clock or VirtualClock(start=datetime(2026, 10, 7, 9, tzinfo=TBILISI), speed=0)
    return OccupancyFeed(source, clock, interval=0.01, heartbeat=heartbeat)


async def next_changes(updates):
    return (await asyncio.wait_for(anext(updates), 5)).changes


def test_listeners_get_everything_first_and_then_only_changes():
    async def scenario():
        source = FakeSource()
        feed = make_feed(source)
        first, second = feed.updates(), feed.updates()
        assert await next_changes(first) == {1: FREE, 2: FREE}
        source.statuses[1] = BOOKED
        assert await next_changes(first) == {1: BOOKED}
        assert await next_changes(second) == {1: BOOKED, 2: FREE}
        # A change that was undone before a listener looked is not reported to it.
        await first.aclose()
        source.statuses[2] = BOOKED
        assert await next_changes(second) == {2: BOOKED}
        await second.aclose()

    asyncio.run(scenario())


def test_polling_stops_without_listeners_and_starts_again():
    async def scenario():
        source = FakeSource()
        feed = make_feed(source)
        updates = feed.updates()
        await next_changes(updates)
        await updates.aclose()
        await asyncio.sleep(0.05)
        reads = source.reads
        await asyncio.sleep(0.05)
        assert source.reads == reads

        source.statuses[1] = BOOKED
        again = feed.updates()
        assert await next_changes(again) == {1: BOOKED, 2: FREE}  # nothing stale
        await again.aclose()

    asyncio.run(scenario())


def test_an_outage_is_silent_and_recovers():
    async def scenario():
        source = FakeSource()
        updates = make_feed(source, heartbeat=0).updates()
        await next_changes(updates)
        assert await next_changes(updates) == {}  # a sign of life
        source.broken = True
        waiting = asyncio.ensure_future(anext(updates))
        await asyncio.sleep(0.1)
        if waiting.done():  # read just before the outage
            waiting = asyncio.ensure_future(anext(updates))
            await asyncio.sleep(0.1)
        assert not waiting.done()
        source.broken = False
        source.statuses[1] = BOOKED
        assert (await asyncio.wait_for(waiting, 5)).changes == {1: BOOKED}
        await updates.aclose()

    asyncio.run(scenario())


@pytest.fixture
def live_app(app, factory, clock):
    use_database(app, factory, clock)
    feed = make_feed(MockDataSource(factory), clock)
    app.dependency_overrides[get_occupancy_feed] = lambda: feed
    return app


def test_a_booking_reaches_other_users_over_the_websocket(live_app, clock):
    start = clock.now()
    body = {
        "spot_id": 1,
        "start": start.isoformat(),
        "end": (start + timedelta(hours=1)).isoformat(),
    }
    with TestClient(live_app) as client, client.websocket_connect("/ws/occupancy") as ws:
        everything = ws.receive_json()
        assert everything["at"] == start.isoformat()
        assert len(everything["spots"]) == 15
        assert set(everything["spots"].values()) == {"free"}

        booking = client.post("/api/bookings", json=body, headers=auth(1)).json()["id"]
        assert ws.receive_json()["spots"] == {"1": "booked"}
        client.delete(f"/api/bookings/{booking}", headers=auth(1))
        assert ws.receive_json()["spots"] == {"1": "free"}


def test_leaving_soon_reaches_other_users_with_the_time(live_app, clock):
    start = clock.now()
    body = {
        "spot_id": 1,
        "start": start.isoformat(),
        "end": (start + timedelta(hours=1)).isoformat(),
    }
    with TestClient(live_app) as client, client.websocket_connect("/ws/occupancy") as ws:
        assert ws.receive_json()["leaving"] == {}
        booking = client.post("/api/bookings", json=body, headers=auth(1)).json()["id"]
        path = f"/api/bookings/{booking}"
        client.post(f"{path}/check-in", json={"method": "button"}, headers=auth(1))
        while ws.receive_json()["spots"] != {"1": "occupied"}:
            pass

        for minutes in (10, 5):  # the second time only the countdown changes
            client.post(f"{path}/leaving-soon", json={"minutes": minutes}, headers=auth(1))
            update = ws.receive_json()
            assert update["spots"] == {"1": "leaving_soon"}
            assert update["leaving"] == {"1": (start + timedelta(minutes=minutes)).isoformat()}
