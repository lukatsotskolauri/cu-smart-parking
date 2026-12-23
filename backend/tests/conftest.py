from datetime import datetime
from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.api.health import get_db_check
from app.core.clock import TBILISI, VirtualClock, get_clock
from app.core.config import get_settings
from app.core.db import get_session
from app.core.security import create_access_token
from app.datasources import get_data_source
from app.datasources.mock import MockDataSource
from app.main import create_app
from app.models import Lot, Spot, SpotType, User, UserRole, Zone
from app.services.predictions import Predictor, get_predictor

TEST_DATABASE = "parking_test"
#: Users 1..n and as many extra spots (ids from 10) in the ``factory`` fixture.
PARALLEL = 10


@pytest.fixture
def app():
    application = create_app(run_jobs=False)
    application.dependency_overrides[get_db_check] = lambda: lambda: True
    return application


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def db_engine():
    """A freshly migrated ``parking_test`` database, separate from the development one."""
    url = make_url(get_settings().database_url)
    admin = create_engine(url, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3})
    try:
        with admin.connect() as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
            conn.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    except OperationalError:
        pytest.skip("PostgreSQL is not running (start it with `make db`)")
    finally:
        admin.dispose()

    test_url = url.set(database=TEST_DATABASE)
    config = Config(Path(__file__).parents[1] / "alembic.ini")
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
    config.attributes["database_url"] = test_url.render_as_string(hide_password=False)
    command.upgrade(config, "head")

    engine = create_engine(test_url)
    yield engine
    engine.dispose()


@pytest.fixture
def session_factory(db_engine):
    """Sessions whose commits are rolled back after the test."""
    with db_engine.connect() as connection:
        transaction = connection.begin()
        yield sessionmaker(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        transaction.rollback()


@pytest.fixture
def db(session_factory) -> Session:
    with session_factory() as session:
        yield session


@pytest.fixture
def clock():
    """Frozen at a Wednesday morning; tests move it with ``advance``."""
    return VirtualClock(start=datetime(2026, 10, 7, 9, 0, tzinfo=TBILISI), speed=0)


def use_database(app, factory, clock) -> None:
    """Point the app at a test database and a test clock."""

    def session():
        with factory() as s:
            yield s

    app.dependency_overrides[get_session] = session
    app.dependency_overrides[get_data_source] = lambda: MockDataSource(factory)
    app.dependency_overrides[get_clock] = lambda: clock
    predictor = Predictor(factory)
    app.dependency_overrides[get_predictor] = lambda: predictor


@pytest.fixture
def api(app, client, session_factory, clock):
    """Client of the full app on the test database and the test clock."""
    use_database(app, session_factory, clock)
    return client


def add_parking(db, users: int = 3) -> None:
    """One lot with one zone, a spot of every type (ids 1-4), one more regular spot (5), and
    users."""
    db.add(Lot(id=1, code="W", name_ka="ლ", name_en="Lot", outline=[], entrance_distance_m=1))
    db.flush()
    db.add(
        Zone(
            id=1,
            lot_id=1,
            code="A",
            name_ka="ა",
            name_en="A",
            x=0,
            y=0,
            entrance_distance_m=1,
            capacity=5,
        )
    )
    db.flush()
    types = [SpotType.REGULAR, SpotType.DISABLED, SpotType.STAFF, SpotType.EV, SpotType.REGULAR]
    db.add_all(
        Spot(id=n, zone_id=1, code=f"A-{n:03d}", type=kind, x=n, y=0)
        for n, kind in enumerate(types, start=1)
    )
    add_users(db, users)


def add_users(db, users: int = 3) -> None:
    """Users 1..n are students; 101 is staff, 102 disabled, 103 admin."""
    roles = dict.fromkeys(range(1, users + 1), UserRole.STUDENT)
    roles |= {101: UserRole.STAFF, 102: UserRole.DISABLED, 103: UserRole.ADMIN}
    db.add_all(
        User(
            id=n,
            full_name=f"მომხმარებელი {n}",
            email=f"user{n}@cu.example",
            role=role,
            plate_number=f"AA-{n:03d}-BB",
        )
        for n, role in roles.items()
    )
    db.commit()


@pytest.fixture
def parking(db):
    add_parking(db)


@pytest.fixture
def factory(db_engine):
    """Sessions on separate connections, for races and threads: these really commit."""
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
        connection.execute(text("TRUNCATE lots, zones, users RESTART IDENTITY CASCADE"))


def auth(user_id: int) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}
