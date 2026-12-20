from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.core.clock import TBILISI, VirtualClock, get_clock
from app.core.config import Settings
from app.datasources.mock.config import DEFAULT_CONFIG

URL = "/api/dev/clock"


@pytest.fixture
def clock(app):
    clock = VirtualClock(start=datetime(2026, 10, 7, 8, 0, tzinfo=TBILISI), speed=0)
    app.dependency_overrides[get_clock] = lambda: clock
    return clock


def test_read(client, clock):
    assert client.get(URL).json() == {
        "now": "2026-10-07T08:00:00+04:00",
        "speed": 0,
        "timezone": "Asia/Tbilisi",
    }


def test_set_advance_and_speed_in_one_request(client, clock):
    body = {"set": "2026-12-16T05:00:00Z", "advance_minutes": 30, "speed": 0}
    r = client.post(URL, json=body)
    assert r.status_code == 200
    assert r.json()["now"] == "2026-12-16T09:30:00+04:00"
    client.post(URL, json={"speed": 60})
    assert clock.speed == 60


def test_reset_returns_to_the_start(client, clock):
    client.post(URL, json={"advance_minutes": 300})
    r = client.post(URL, json={"reset": True})
    assert r.json()["speed"] == 1
    assert r.json()["now"].startswith("2026-10-07T08:00:")


@pytest.mark.parametrize("env", ["dev", "prod"])
def test_default_clock_starts_at_the_demo_moment_only_in_dev(monkeypatch, env):
    monkeypatch.setattr(
        "app.core.config.get_settings", lambda: Settings(app_env=env, jwt_secret="x" * 32)
    )
    default_clock = get_clock.__wrapped__()  # bypass the cache
    since_demo_start = default_clock.now() - DEFAULT_CONFIG.demo_start
    assert (timedelta(0) <= since_demo_start < timedelta(minutes=1)) == (env == "dev")


@pytest.mark.parametrize(
    "body",
    [{}, {"set": None}, {"set": "2026-12-16T09:00:00"}, {"speed": -1}, {"unknown": 1}],
)
def test_invalid_request_is_rejected(client, clock, body):
    assert client.post(URL, json=body).status_code == 422
    assert clock.now() == datetime(2026, 10, 7, 8, 0, tzinfo=TBILISI)


def test_not_available_outside_dev_mode(monkeypatch):
    monkeypatch.setattr(main, "get_settings", lambda: Settings(app_env="prod", jwt_secret="x" * 32))
    with TestClient(main.create_app(run_jobs=False)) as client:
        assert client.get(URL).status_code == 404
        assert client.post(URL, json={"speed": 2}).status_code == 404
        assert client.get("/api/auth/dev-users").status_code == 404
        assert client.post("/api/auth/dev-login", json={"user_id": 1}).status_code == 404
