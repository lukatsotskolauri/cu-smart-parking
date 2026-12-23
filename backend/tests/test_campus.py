"""The campus map API: lots with their load, roads, buildings and the gate."""

from datetime import timedelta

import pytest

from app.models import Event, EventType
from tests.conftest import add_users, auth
from tests.test_search import insert_layout, layout  # noqa: F401 (fixture)


@pytest.fixture
def campus(db, layout):  # noqa: F811
    insert_layout(db, layout)
    add_users(db)


def test_campus_map(api, campus, layout):  # noqa: F811
    body = api.get("/api/campus").json()
    lots = {lot["code"]: lot for lot in body["lots"]}
    assert list(lots) == ["W", "C", "NE"]
    assert {code: lot["total"] for code, lot in lots.items()} == {"W": 52, "C": 14, "NE": 66}
    assert all(lot["free"] == lot["total"] for lot in lots.values())
    assert lots["W"]["name_en"] == "West lot" and lots["NE"]["name_ka"]
    assert len(lots["W"]["outline"]) >= 4
    zone_codes = {z["id"]: z["code"] for z in layout.zones}
    assert [zone_codes[z] for z in lots["W"]["zone_ids"]] == ["W1", "W2"]
    kinds = {f["code"]: f["kind"] for f in body["features"]}
    assert kinds["ENT-1"] == "entrance" and kinds["main"] == "building"
    assert kinds["pata-saakadze"] == "street" and kinds["aspindza"] == "road"
    # The campus: every lot and the gate are inside; the public streets go on beyond it.
    min_x, min_y, max_x, max_y = body["bounds"]
    for lot in lots.values():
        assert all(min_x <= x <= max_x and min_y <= y <= max_y for x, y in lot["outline"])
    street = next(f for f in body["features"] if f["code"] == "pata-saakadze")
    assert (
        min(x for x, _ in street["points"]) < min_x and max(x for x, _ in street["points"]) > max_x
    )


def test_lot_load_follows_the_spots(api, db, campus, layout, clock):  # noqa: F811
    west = [s["id"] for s in layout.spots if s["code"].startswith("W1-")][:10]
    db.add_all(
        Event(spot_id=spot, type=EventType.ENTER, timestamp=clock.now() - timedelta(hours=1))
        for spot in west
    )
    db.commit()
    regular = next(
        s["id"] for s in layout.spots if s["code"].startswith("NE") and s["type"] == "regular"
    )
    period = {
        "start": clock.now().isoformat(),
        "end": (clock.now() + timedelta(hours=1)).isoformat(),
    }
    api.post("/api/bookings", json={"spot_id": regular, **period}, headers=auth(1))
    lots = {lot["code"]: lot for lot in api.get("/api/campus").json()["lots"]}
    assert (lots["W"]["occupied"], lots["W"]["free"]) == (10, 42)
    assert (lots["NE"]["booked"], lots["NE"]["free"]) == (1, 65)
    assert lots["C"]["free"] == 14


def test_zones_carry_their_lot_and_outline(api, campus):
    zones = api.get("/api/zones").json()
    assert {z["code"]: z["lot_id"] for z in zones} == {
        "W1": 1,
        "W2": 1,
        "C1": 2,
        "NE1": 3,
        "NE2": 3,
    }
    assert all(len(z["outline"]) == 4 for z in zones)
    spots = api.get(f"/api/zones/{zones[0]['id']}/spots").json()["spots"]
    assert all(s["walk_m"] > 0 for s in spots)
