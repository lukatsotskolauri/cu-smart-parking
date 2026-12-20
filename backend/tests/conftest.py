from pathlib import Path

import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from alembic import command
from app.api.health import get_db_check
from app.core.config import get_settings
from app.main import create_app

TEST_DATABASE = "parking_test"


@pytest.fixture
def app():
    application = create_app()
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
