"""The presentation simulator: drivers, metrics, both policies, the live runner and its reset."""

from dataclasses import replace
from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from app.core.clock import TBILISI, VirtualClock
from app.core.config import get_settings
from app.datasources import OccupancySnapshot, SpotState, SpotStatus
from app.datasources.mock import MockDataSource
from app.datasources.mock.config import DEFAULT_CONFIG
from app.datasources.mock.seed import seed
from app.models import AppSetting, Booking, Payment, Spot, SpotType, User, UserRole, Zone
from app.services import jobs
from app.simulation.engine import Engine, Policy
from app.simulation.metrics import Metrics
from app.simulation.plan import assign_users, draw
from app.simulation.runner import SNAPSHOT_KEY, Runner, Snapshot, Status
from app.simulation.scenarios import SCENARIOS, SIM_DAY, Phase, Scenario
from tests.conftest import auth, use_database

ZONES = ["C1", "NE1", "NE2", "W1", "W2"]
#: Part of the morning rush: quick, and enough to fill part of the lot.
SHORT = Scenario(
    "peak",
    time(8, 0),
    time(8, 45),
    (Phase(time(8, 0), time(8, 45), 1.2),),
    stay_minutes=(30, 60),
)


# --- scenarios and drivers ---


def test_the_simulated_day_comes_after_the_seeded_history():
    assert SIM_DAY > DEFAULT_CONFIG.history_end
    assert SIM_DAY.weekday() < 5
    assert set(SCENARIOS) == {"normal", "peak", "surge", "lecture_end", "zone_closed"}


def test_a_surge_doubles_the_demand():
    peak, surge = SCENARIOS["peak"], SCENARIOS["surge"]
    assert surge.rate(time(8, 30)) == 2 * peak.rate(time(8, 30)) > 0
    assert peak.rate(time(12, 0)) == 0
    assert SCENARIOS["zone_closed"].closed_zones == ("C1",)
    assert SCENARIOS["lecture_end"].mass_exit is not None


def test_drivers_are_the_same_for_the_same_seed():
    one = draw(SCENARIOS["peak"], SIM_DAY, 1, ZONES)
    assert one == draw(SCENARIOS["peak"], SIM_DAY, 1, ZONES)
    assert one != draw(SCENARIOS["peak"], SIM_DAY, 2, ZONES)
    surge = draw(SCENARIOS["surge"], SIM_DAY, 1, ZONES)
    assert 1.5 * len(one) < len(surge) < 2.5 * len(one)


def test_drivers_come_early_late_or_not_at_all():
    drivers = draw(SCENARIOS["surge"], SIM_DAY, 1, ZONES)
    no_shows = [d for d in drivers if d.arrive_at is None]
    came = [d for d in drivers if d.arrive_at is not None]
    assert 0 < len(no_shows) < 0.2 * len(drivers)
    assert any(d.arrive_at < d.start for d in came)
    assert any(d.arrive_at > d.start + timedelta(minutes=5) for d in came)
    # Never so early that the check-in would refuse them.
    assert all(d.start - d.arrive_at <= timedelta(minutes=12) for d in came)
    assert all(d.request_at <= d.start < d.end for d in drivers)
    assert all(d.leave_at > d.arrive_at for d in came)
    assert {d.preferred_zone for d in drivers} <= set(ZONES)


def test_closed_sections_are_nobody_s_wish():
    drivers = draw(SCENARIOS["zone_closed"], SIM_DAY, 1, ZONES)
    assert "C1" not in {d.preferred_zone for d in drivers}


def test_a_user_never_drives_two_cars_at_once():
    drivers = draw(SCENARIOS["surge"], SIM_DAY, 1, ZONES)
    needed = assign_users(drivers, 10, max_per_day=3)
    assert needed >= 10
    by_user: dict[int, list] = {}
    for d in drivers:
        by_user.setdefault(d.user, []).append(d)
    for trips in by_user.values():
        assert len(trips) <= 3
        trips.sort(key=lambda d: d.request_at)
        for before, after in zip(trips, trips[1:], strict=False):
            done = before.leave_at if before.arrive_at else before.end
            assert after.request_at >= done


# --- metrics ---


def _snapshot(states: dict[str, tuple[int, int]]) -> OccupancySnapshot:
    """Section -> (taken, free)."""
    spots, n = [], 0
    for zone, (taken, free) in states.items():
        for k in range(taken + free):
            n += 1
            status = SpotStatus.OCCUPIED if k < taken else SpotStatus.FREE
            spots.append(SpotState(n, f"{zone}-{k}", zone, SpotType.REGULAR, status))
    return OccupancySnapshot(datetime(2026, 12, 21, 9, tzinfo=TBILISI), tuple(spots))


def test_balance_counts_a_full_section_only_while_another_has_room():
    metrics = Metrics()
    metrics.sample(_snapshot({"A": (10, 0), "B": (2, 8)}), 0.9)  # a break
    metrics.sample(_snapshot({"A": (9, 1), "B": (2, 8)}), 0.9)  # at the limit: fine
    metrics.sample(_snapshot({"A": (10, 0), "B": (10, 0)}), 0.9)  # all full: no imbalance
    summary = metrics.summary(datetime(2026, 12, 21, 9, tzinfo=TBILISI))
    assert summary["balance_score"] == round(2 / 3, 3)
    assert [z["load"] for z in summary["zones"]] == [1.0, 1.0]
    assert summary["avg_max_load"] == round((1 + 0.9 + 1) / 3, 3)


def test_bookings_per_minute_look_at_the_last_quarter_hour():
    metrics = Metrics()
    now = datetime(2026, 12, 21, 9, tzinfo=TBILISI)
    metrics.booked_at.extend([now - timedelta(minutes=m) for m in (1, 2, 3, 20)])
    assert metrics.per_minute(now) == 3 / 15
    assert Metrics().summary(now)["avg_walk_m"] is None


# --- runs on the seeded campus ---


@pytest.fixture(scope="module")
def world(db_engine):
    """The mock campus and its users, without history, once for the module."""
    with db_engine.connect() as connection:
        transaction = connection.begin()
        factory = sessionmaker(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        with factory() as session:
            seed(session, replace(DEFAULT_CONFIG, history_months=0))
        yield connection
        transaction.rollback()


@pytest.fixture
def sessions(world):
    """Sessions of one test, on the seeded campus; rolled back after it."""
    savepoint = world.begin_nested()
    yield sessionmaker(bind=world, expire_on_commit=False, join_transaction_mode="create_savepoint")
    savepoint.rollback()


def _engine(sessions, policy=Policy.AI, scenario=SHORT, clock=None) -> Engine:
    return Engine(
        scenario,
        policy,
        session_factory=sessions,
        source=MockDataSource(sessions),
        clock=clock or VirtualClock(speed=0),
        settings=get_settings(),
    )


def _play(engine: Engine) -> dict:
    engine.setup()
    while not engine.finished:
        engine.advance(30)
    return engine.summary()


@pytest.fixture(scope="module")
def runs(world):
    """Both policies on the same short scenario, once for the module: (engine, summary,
    bookings in the database)."""
    played = {}
    for policy in Policy:
        savepoint = world.begin_nested()
        sessions = sessionmaker(
            bind=world, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        engine = _engine(sessions, policy)
        summary = _play(engine)
        with sessions() as session:
            booked = session.scalar(
                select(func.count())
                .select_from(Booking)
                .where(Booking.check_in_deadline.is_not(None))
            )
        played[policy] = engine, summary, booked
        savepoint.rollback()
    return played


def test_the_ai_policy_books_through_the_services_and_explains_itself(runs):
    engine, summary, booked = runs[Policy.AI]
    assert summary["requests"] == len(engine.drivers) > 30
    assert summary["booked"] == booked > 25
    assert summary["check_ins"] > 0
    assert summary["avg_walk_m"] is not None
    assert summary["check_outs"] > 0
    assert summary["revenue"] != "0.00"  # paid after leaving (simulated)
    assert sum(z["occupied"] + z["booked"] for z in summary["zones"]) > 20
    assert {z["code"] for z in summary["zones"]} == set(ZONES)
    kinds = {e.kind for e in engine.log}
    assert "astar" in kinds
    astar = next(e for e in engine.log if e.kind == "astar")
    assert astar.area == "search"
    assert astar.text.en.startswith("A* chose ") and "A*" in astar.text.ka
    assert [e.seq for e in engine.log] == list(range(1, len(engine.log) + 1))


def test_without_ai_the_same_drivers_walk_further(runs):
    ai, with_ai, _ = runs[Policy.AI]
    random, without, _ = runs[Policy.RANDOM]
    assert [d.request_at for d in ai.drivers] == [d.request_at for d in random.drivers]
    assert with_ai["booked"] == without["booked"]
    assert with_ai["avg_walk_m"] < without["avg_walk_m"]
    assert with_ai["avg_drive_m"] < without["avg_drive_m"]
    assert "random" in {e.kind for e in random.log}
    assert "astar" not in {e.kind for e in random.log}


def test_minimax_picks_another_section_when_the_wished_one_is_contested(sessions):
    engine = _engine(sessions)
    engine.setup()
    engine.advance(10)
    driver = next(d for d in engine.drivers if d.preferred_zone == "W1")
    with sessions() as session:
        w1 = session.scalar(select(Zone.id).where(Zone.code == "W1"))
        for spot in session.scalars(select(Spot).where(Spot.zone_id == w1)):
            spot.is_active = False  # W1 is full
        session.commit()
        user = session.get_one(User, engine.users[driver.user])
        loads = {z.code: z for z in engine.metrics.zones}
        loads["W1"] = replace(loads["W1"], free=0)
        engine.metrics.zones = list(loads.values())
        engine._rivals = (engine.now, 3)
        wish = engine._contested_wish(session, driver, user)
        assert wish != "W1"
        said = engine.log[-1]
        assert said.kind == "minimax" and said.area == "search"
        assert said.text.en.startswith("Minimax/Alpha-Beta: W1 has 0 spots")
        loads["W1"] = replace(loads["W1"], free=20)
        engine.metrics.zones = list(loads.values())
        assert engine._contested_wish(session, driver, user) == "W1"  # room enough: no game
        for spot in session.scalars(select(Spot).where(Spot.zone_id == w1)):
            spot.is_active = True
        session.commit()


def test_a_closed_section_gets_no_cars(sessions):
    engine = _engine(sessions, scenario=replace(SHORT, closed_zones=("C1",)))
    summary = _play(engine)
    assert "C1" not in {z["code"] for z in summary["zones"]}  # closed spots are not shown
    assert engine.log[0].kind == "zone_closed"
    with sessions() as session:
        in_c1 = session.scalar(
            select(func.count())
            .select_from(Booking)
            .join(Spot, Spot.id == Booking.spot_id)
            .join(Zone, Zone.id == Spot.zone_id)
            .where(Zone.code == "C1")
        )
        assert in_c1 == 0


def test_a_lecture_that_ends_empties_its_section(sessions):
    scenario = SCENARIOS["lecture_end"]
    engine = _engine(sessions, scenario=replace(scenario, start=time(12, 45), end=time(13, 40)))
    engine.setup()
    engine.advance(35)  # to 13:20
    before = next(z for z in engine.metrics.zones if z.code == "W1").occupied
    engine.advance(20)
    after = next(z for z in engine.metrics.zones if z.code == "W1").occupied
    assert "lecture_end" in {e.kind for e in engine.log}
    assert before > 5
    assert after < before / 2


# --- the live runner ---


def _counts(sessions) -> dict:
    with sessions() as session:
        return {
            "bookings": session.scalar(select(func.count()).select_from(Booking)),
            "payments": session.scalar(select(func.count()).select_from(Payment)),
            "users": session.scalar(select(func.count()).select_from(User)),
            "trust": sorted(session.execute(select(User.id, User.trust_score)).all()),
            "spots": sorted(session.execute(select(Spot.id, Spot.is_active, Spot.type)).all()),
        }


def test_reset_returns_to_the_state_before_the_run(sessions):
    before = _counts(sessions)
    clock = VirtualClock(start=datetime(2026, 12, 18, 9, 45, tzinfo=TBILISI), speed=1)
    runner = Runner(sessions, MockDataSource(sessions), clock, get_settings(), background=False)
    try:
        runner.start("zone_closed", 10, Policy.AI)
        assert jobs.held.is_set()
        assert clock.speed == 0
        for _ in range(4):  # 40 minutes
            runner.step()
        state = runner.state()
        assert state["status"] == "running" and state["dirty"]
        assert state["metrics"]["booked"] > 0
        assert state["log"]
        assert runner.state(since=state["log"][-1].seq)["log"] == []
        assert _counts(sessions) != before

        runner.pause()
        runner.step()
        assert runner.state()["metrics"]["now"] == state["metrics"]["now"]

        runner.reset()
        assert runner.status == Status.IDLE
        assert _counts(sessions) == before
        assert clock.now() >= datetime(2026, 12, 18, 9, 45, tzinfo=TBILISI)
        assert clock.now() < datetime(2026, 12, 18, 9, 50, tzinfo=TBILISI)
        assert clock.speed == 1
        assert not jobs.held.is_set()
        with sessions() as session:
            assert session.get(AppSetting, SNAPSHOT_KEY) is None
    finally:
        jobs.held.clear()


def test_a_new_scenario_starts_from_the_state_before_the_first(sessions):
    before = _counts(sessions)
    runner = Runner(
        sessions, MockDataSource(sessions), VirtualClock(speed=1), get_settings(), background=False
    )
    try:
        runner.start("peak", 10, Policy.AI)
        for _ in range(3):
            runner.step()
        runner.start("zone_closed", 10, Policy.RANDOM)  # resets first
        assert runner.state()["metrics"]["booked"] == 0
        runner.step()
        runner.reset()
        assert _counts(sessions) == before
    finally:
        jobs.held.clear()


def test_the_snapshot_survives_a_restart(sessions):
    with sessions() as session:
        snapshot = Snapshot.take(session, VirtualClock(speed=0))
    copy = Snapshot.from_json(snapshot.to_json())
    assert copy == snapshot


def test_live_bookings_from_before_the_run_are_put_back(sessions):
    """The jobs of the simulated day would make an earlier booking a no-show."""
    clock = VirtualClock(start=datetime(2026, 12, 18, 9, 45, tzinfo=TBILISI), speed=0)
    with sessions() as session:
        user = session.scalars(select(User).where(User.role == UserRole.STUDENT)).first()
        spot = session.scalars(select(Spot).where(Spot.type == "regular")).first()
        from app.services.bookings import BookingService

        booking = BookingService(session, MockDataSource(sessions), clock, get_settings()).create(
            user, spot.id, clock.now() + timedelta(minutes=30), clock.now() + timedelta(hours=2)
        )
        session.commit()
        booking_id = booking.id
    runner = Runner(sessions, MockDataSource(sessions), clock, get_settings(), background=False)
    try:
        runner.start("peak", 10, Policy.AI)
        runner.step()
        with sessions() as session:
            assert session.get(Booking, booking_id).status == "no_show"
        runner.reset()
        with sessions() as session:
            assert session.get(Booking, booking_id).status == "booked"
    finally:
        jobs.held.clear()


# --- the API ---


@pytest.fixture
def sim_api(app, client, sessions, monkeypatch):
    from app.api import sim

    clock = VirtualClock(start=datetime(2026, 12, 18, 9, 45, tzinfo=TBILISI), speed=0)
    use_database(app, sessions, clock)
    runner = Runner(sessions, MockDataSource(sessions), clock, get_settings(), background=False)
    app.dependency_overrides[sim.get_runner] = lambda: runner
    yield client, runner
    jobs.held.clear()


def _user(sessions, role: UserRole) -> int:
    with sessions() as session:
        return session.scalar(select(User.id).where(User.role == role).limit(1))


def test_the_simulator_is_for_admins_unless_in_demo_mode(sim_api, sessions, monkeypatch):
    client, _ = sim_api
    student = auth(_user(sessions, UserRole.STUDENT))
    monkeypatch.setattr(get_settings(), "demo_mode", False)
    assert client.get("/api/sim", headers=student).status_code == 403
    assert client.get("/api/sim").status_code == 401
    admin = auth(_user(sessions, UserRole.ADMIN))
    body = client.get("/api/sim", headers=admin).json()
    assert body["status"] == "idle"
    assert len(body["scenarios"]) == 5
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    assert client.get("/api/sim", headers=student).status_code == 200


def test_start_pause_and_reset_through_the_api(sim_api, sessions):
    client, runner = sim_api
    admin = auth(_user(sessions, UserRole.ADMIN))
    assert (
        client.post("/api/sim/start", json={"scenario": "nope"}, headers=admin).status_code == 422
    )
    started = client.post("/api/sim/start", json={"scenario": "peak", "speed": 5}, headers=admin)
    assert started.status_code == 200
    assert started.json()["status"] == "running" and started.json()["speed"] == 5
    runner.step()
    state = client.get("/api/sim", headers=admin).json()
    assert state["metrics"]["now"].startswith(SIM_DAY.isoformat())
    assert (
        client.post("/api/sim/compare", json={"scenario": "peak"}, headers=admin).status_code == 409
    )
    assert client.post("/api/sim/pause", headers=admin).json()["status"] == "paused"
    reset = client.post("/api/sim/reset", headers=admin).json()
    assert reset["status"] == "idle" and not reset["dirty"]
