"""Races need real, separate connections, so these tests commit and clean up afterwards."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.models import Booking, User
from app.services.jobs import run_due_jobs
from tests.conftest import PARALLEL, auth, use_database


def book_in_parallel(app, factory, clock, requests):
    """Send one booking per (user, spot) at the same moment, all for the same hour."""
    use_database(app, factory, clock)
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


def test_one_booking_is_cancelled_ten_times_at_once(app, factory, clock):
    """Only one request may cancel it, and the points are taken only once."""
    use_database(app, factory, clock)
    now = clock.now()
    period = {"start": now.isoformat(), "end": (now + timedelta(hours=1)).isoformat()}
    client = TestClient(app)
    created = client.post("/api/bookings", json={"spot_id": 1, **period}, headers=auth(1))
    url = f"/api/bookings/{created.json()['id']}"
    barrier = Barrier(PARALLEL)

    def cancel(_):
        client = TestClient(app)
        barrier.wait()
        return client.delete(url, headers=auth(1)).status_code

    with ThreadPoolExecutor(PARALLEL) as pool:
        assert Counter(pool.map(cancel, range(PARALLEL))) == {200: 1, 409: PARALLEL - 1}
    with factory() as db:
        assert db.get(User, 1).trust_score == 95


def test_no_show_job_and_cancellations_do_not_block_each_other(app, factory, clock):
    """Both change the booking and the trust score, in a different order."""
    use_database(app, factory, clock)
    now = clock.now()
    period = {"start": now.isoformat(), "end": (now + timedelta(hours=1)).isoformat()}
    bookings = {
        user: TestClient(app)
        .post("/api/bookings", json={"spot_id": 9 + user, **period}, headers=auth(user))
        .json()["id"]
        for user in range(1, PARALLEL + 1)
    }
    clock.advance(15)  # every booking is due as a no-show
    barrier = Barrier(PARALLEL + 2)

    def cancel(user):
        client = TestClient(app)
        barrier.wait()
        client.delete(f"/api/bookings/{bookings[user]}", headers=auth(user))

    def job():
        barrier.wait()
        for _ in range(5):
            with factory() as session:
                run_due_jobs(session, clock.now(), get_settings())

    with ThreadPoolExecutor(PARALLEL + 2) as pool:
        tasks = [pool.submit(cancel, user) for user in bookings]
        tasks += [pool.submit(job) for _ in range(2)]
        for task in tasks:
            task.result(timeout=20)
    with factory() as db:
        for user, booking_id in bookings.items():
            lost = {"cancelled": 5, "no_show": 10}[db.get(Booking, booking_id).status]
            assert db.get(User, user).trust_score == 100 - lost
