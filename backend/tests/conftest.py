import pytest
from fastapi.testclient import TestClient

from app.api.health import get_db_check
from app.main import create_app


@pytest.fixture
def app():
    application = create_app()
    application.dependency_overrides[get_db_check] = lambda: lambda: True
    return application


@pytest.fixture
def client(app):
    with TestClient(app) as c:
        yield c
