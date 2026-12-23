from datetime import datetime

from app.api.health import get_db_check


def test_health_ok(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["data_source"] == "mock"
    assert body["dev_mode"] is True
    assert body["timezone"] == "Asia/Tbilisi"
    assert datetime.fromisoformat(body["virtual_time"]).utcoffset() is not None


def test_health_degraded_when_db_down(app, client):
    app.dependency_overrides[get_db_check] = lambda: lambda: False
    body = client.get("/api/health").json()
    assert body["status"] == "degraded"
    assert body["database"] == "unavailable"
