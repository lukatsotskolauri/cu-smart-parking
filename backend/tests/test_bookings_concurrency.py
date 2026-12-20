"""Races need real, separate connections, so these tests commit and clean up afterwards."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import sessionmaker

from app.core.clock import get_clock
from app.core.db import get_session
from app.datasources import get_data_source
from app.datasources.mock import MockDataSource
from app.models import Booking, Spot, SpotType
from tests.conftest import add_parking, auth

PARALLEL = 10


@pytest.fixture
def factory(db_engine):
    factory = sessionmaker(bind=db_engine, expire_on_commit=False)
    with factory() as db:
        add_parking(db, users=PARALLEL)
        db.add_all(
            Spot(id=10 + n, zone_id=1, code=f"A-1{n:02d}", type=SpotType.REGULAR, x=n, y=9)
            for n in range(PARALLEL)
        )
        db.commit()
    yield factory
    with db_engine.begin() as connection:
        connection.execute(text("TRUNCATE zones, users RESTART IDENTITY CASCADE"))


def book_in_parallel(app, factory, clock, requests):
    """Send one booking per (user, spot) at the same moment, all for the same hour."""

    def session():
        with factory() as s:
            yield s

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_data_source] = lambda: MockDataSource(factory)
    app.dependency_overrides[get_clock] = lambda: clock
    barrier = Barrier(len(requests))
    period = {
        "start": (clock.now() + timedelta(hours=1)).isoformat(),
        "end": (clock.now() + timedelta(hours=2)).isoformat(),
    }

    def send(request):
        user, spot = request
        client = TestClient(app)
        barrier.wait()
        return client.post("/api/bookings", json={"spot_id": spot, **period}, headers=auth(user))

    with ThreadPoolExecutor(len(requests)) as pool:
        responses = list(pool.map(send, requests))
    with factory() as db:
        stored = db.scalar(select(func.count()).select_from(Booking))
    return Counter((r.status_code, r.json().get("detail")) for r in responses), stored


def test_ten_users_book_the_same_spot_at_once(app, factory, clock):
    requests = [(user, 1) for user in range(1, PARALLEL + 1)]
    results, stored = book_in_parallel(app, factory, clock, requests)
    assert results == {(201, None): 1, (409, "errors.spot_taken"): PARALLEL - 1}
    assert stored == 1


def test_one_user_books_ten_spots_at_once(app, factory, clock):
    requests = [(1, 10 + n) for n in range(PARALLEL)]
    results, stored = book_in_parallel(app, factory, clock, requests)
    assert results == {(201, None): 1, (409, "errors.active_booking_exists"): PARALLEL - 1}
    assert stored == 1
