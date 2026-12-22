"""The lecture schedule: windows, suggestions, the mock timetable and cancelled lectures."""

from datetime import date, datetime, time, timedelta

import pytest

from app.core.clock import TBILISI
from app.core.config import get_settings
from app.datasources.mock import MockDataSource
from app.datasources.mock.config import DEFAULT_CONFIG
from app.datasources.mock.generator import build_timetables, other_timetable
from app.models import Lecture, Notification, NotificationType, User
from app.services.jobs import run_due_jobs
from app.services.schedule import LectureDay, windows
from tests.conftest import auth
from tests.test_bookings_api import assert_error
from tests.test_search import insert_layout, layout  # noqa: F401 (a fixture)

WEDNESDAY = date(2026, 10, 7)  # the day of the test clock, 09:00


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), TBILISI)


def lecture(start: tuple[int, int], end: tuple[int, int], day=WEDNESDAY, cancelled=False, n=1):
    return LectureDay(n, f"L{n}", day, at(day, *start), at(day, *end), cancelled)


# --- windows ---


def test_a_lecture_needs_a_booking_from_20_minutes_before_to_10_after():
    (w,) = windows([lecture((10, 30), (11, 50))], get_settings())
    assert (w.start, w.end) == (at(WEDNESDAY, 10, 10), at(WEDNESDAY, 12, 0))


def test_lectures_of_one_day_share_a_booking_while_it_is_allowed():
    days = [
        lecture((9, 0), (10, 20), n=1),
        lecture((10, 30), (11, 50), n=2),
        lecture((12, 0), (13, 20), n=3),
        lecture((13, 30), (14, 50), n=4),  # 08:40-15:00 would be longer than 6 hours
    ]
    first, second = windows(days, get_settings())
    assert (first.start, first.end) == (at(WEDNESDAY, 8, 40), at(WEDNESDAY, 13, 30))
    assert [d.lecture_id for d in first.lectures] == [1, 2, 3]
    assert (second.start, second.end) == (at(WEDNESDAY, 13, 10), at(WEDNESDAY, 15, 0))


def test_a_long_gap_or_another_day_is_another_booking():
    thursday = WEDNESDAY + timedelta(days=1)
    days = [
        lecture((9, 0), (10, 20)),
        lecture((15, 0), (16, 20)),
        lecture((9, 0), (10, 20), thursday),
    ]
    assert len(windows(days, get_settings())) == 3


def test_a_cancelled_lecture_needs_no_booking():
    days = [lecture((9, 0), (10, 20), n=1), lecture((10, 30), (11, 50), cancelled=True, n=2)]
    (w,) = windows(days, get_settings())
    assert w.end == at(WEDNESDAY, 10, 30)


# --- the mock timetable ---


def test_the_mock_timetable_is_the_seeded_schedule():
    seeded = build_timetables(DEFAULT_CONFIG)
    email, rows = next(iter(seeded.items()))
    assert rows and all(r["weekday"] < 5 for r in rows)
    # Users who are not in the seed get a schedule too, the same every time.
    assert other_timetable(DEFAULT_CONFIG, 999) == other_timetable(DEFAULT_CONFIG, 999)
    assert other_timetable(DEFAULT_CONFIG, 999)


def test_cancellations_are_kept_by_the_mock_source(session_factory, db):
    db.add(
        User(id=1, full_name="A", email="a@cu.example", role="student", plate_number="AA-001-BB")
    )
    db.flush()
    db.add(Lecture(id=1, user_id=1, weekday=2, start_time=time(9), end_time=time(10), title="X"))
    db.commit()
    source = MockDataSource(session_factory)
    assert source.set_cancelled(1, WEDNESDAY, True)
    assert source.get_cancellations([1], WEDNESDAY, WEDNESDAY) == {1: {WEDNESDAY}}
    assert (
        source.get_cancellations([1], WEDNESDAY + timedelta(days=1), WEDNESDAY + timedelta(days=9))
        == {}
    )
    assert source.set_cancelled(1, WEDNESDAY, False)
    assert source.get_cancellations([1], WEDNESDAY, WEDNESDAY) == {}
    assert not source.set_cancelled(99, WEDNESDAY, True)


# --- the API ---


@pytest.fixture
def campus(db, layout):  # noqa: F811
    insert_layout(db, layout)
    from tests.conftest import add_users

    add_users(db)


LECTURE = {"weekday": 2, "start_time": "10:30", "end_time": "11:50", "title": "Databases"}


def add(api, user=1, **changes):
    return api.post("/api/schedule/lectures", json={**LECTURE, **changes}, headers=auth(user))


def upcoming(api, user=1):
    response = api.get("/api/schedule/upcoming", headers=auth(user))
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.usefixtures("campus")
class TestScheduleApi:
    def test_add_change_and_delete(self, api):
        lecture = add(api).json()
        assert lecture["start_time"] == "10:30:00" and lecture["title"] == "Databases"
        url = f"/api/schedule/lectures/{lecture['id']}"
        changed = api.put(url, json={**LECTURE, "title": "AI"}, headers=auth(1)).json()
        assert changed["title"] == "AI"
        assert [x["title"] for x in api.get("/api/schedule/lectures", headers=auth(1)).json()] == [
            "AI"
        ]
        # Another driver cannot see or change it.
        assert api.get("/api/schedule/lectures", headers=auth(2)).json() == []
        assert_error(api.put(url, json=LECTURE, headers=auth(2)), 404, "errors.lecture_not_found")
        assert api.delete(url, headers=auth(1)).status_code == 204
        assert api.get("/api/schedule/lectures", headers=auth(1)).json() == []

    def test_bad_lectures(self, api):
        assert add(api, end_time="10:00").status_code == 422
        assert add(api, weekday=7).status_code == 422
        assert add(api, title="").status_code == 422
        assert api.get("/api/schedule/lectures").status_code == 401

    def test_at_most_40_lectures(self, api, db):
        db.add_all(
            Lecture(user_id=1, weekday=n % 5, start_time=time(9), end_time=time(10), title="X")
            for n in range(40)
        )
        db.commit()
        assert_error(add(api), 422, "errors.too_many_lectures", max=40)

    def test_load_the_university_timetable(self, api):
        add(api, title="Mine")
        loaded = api.post("/api/schedule/load-timetable", headers=auth(1)).json()
        expected = other_timetable(DEFAULT_CONFIG, 1)  # user 1 is not in the seed
        assert [(x["weekday"], x["title"]) for x in loaded] == sorted(
            (r["weekday"], r["title"]) for r in expected
        ) or len(loaded) == len(expected)
        assert "Mine" not in [x["title"] for x in loaded]

    def test_a_lecture_without_a_booking_gets_a_suggestion(self, api):
        add(api)
        body = upcoming(api)
        today = [d for d in body["days"] if d["day"] == "2026-10-07"]
        assert [(d["title"], d["booking"]) for d in today] == [("Databases", None)]
        first = body["suggestions"][0]
        assert first["kind"] == "book"
        assert (first["start"], first["end"]) == (
            "2026-10-07T10:10:00+04:00",
            "2026-10-07T12:00:00+04:00",
        )
        assert float(first["price"]) > 0
        methods = [c["method"] for c in first["contributions"]]
        assert {"astar", "forward_chaining", "minimax_alpha_beta", "naive_bayes_hmm"} <= set(
            methods
        )
        # Within the next 7 days there is no other Wednesday.
        assert len(body["suggestions"]) == 1

        # One tap books it; then that day needs nothing more.
        action = first["action"]
        booked = api.post("/api/bookings", json=action["body"], headers=auth(1))
        assert booked.status_code == 201, booked.text
        body = upcoming(api)
        today = [d for d in body["days"] if d["day"] == "2026-10-07"]
        assert today[0]["booking"]["spot_code"] == first["spot_code"]
        assert all(not s["start"].startswith("2026-10-07") for s in body["suggestions"])

    def test_booking_one_block_of_a_day_leaves_the_other(self, api):
        """08:40-13:30 and 13:10-15:00 overlap, but each needs its own booking."""
        for start, end in (
            ("09:00", "10:20"),
            ("10:30", "11:50"),
            ("12:00", "13:20"),
            ("13:30", "14:50"),
        ):
            add(api, start_time=start, end_time=end, title=start)
        morning, afternoon = upcoming(api)["suggestions"]
        assert (morning["start"][11:16], afternoon["start"][11:16]) == ("09:00", "13:10")
        booked = api.post("/api/bookings", json=afternoon["action"]["body"], headers=auth(1))
        assert booked.status_code == 201, booked.text
        body = upcoming(api)
        assert [s["start"][11:16] for s in body["suggestions"]] == ["09:00"]
        assert [d["booking"] is not None for d in body["days"]] == [False, False, False, True]

    def test_a_cancelled_lecture_is_shown_and_needs_no_booking(self, api, clock):
        lecture = add(api).json()
        response = api.post(f"/api/dev/lectures/{lecture['id']}/cancel", json={})
        assert response.json() == {
            "lecture_id": lecture["id"],
            "day": "2026-10-07",
            "cancelled": True,
            "notified": 0,
        }
        body = upcoming(api)
        assert [d["cancelled"] for d in body["days"]] == [True]
        assert body["suggestions"] == []


@pytest.mark.usefixtures("campus")
class TestCancelledLectures:
    def book_for(self, api):
        lecture = add(api).json()
        suggestion = upcoming(api)["suggestions"][0]
        booking = api.post("/api/bookings", json=suggestion["action"]["body"], headers=auth(1))
        return lecture, booking.json()

    def notices(self, api, user=1):
        return [
            n
            for n in api.get("/api/notifications/me", headers=auth(user)).json()
            if n["type"] == "lecture_cancelled"
        ]

    def test_cancelling_a_lecture_asks_to_release_the_spot(self, api):
        lecture, booking = self.book_for(api)
        url = f"/api/dev/lectures/{lecture['id']}/cancel"
        assert api.post(url, json={}).json()["notified"] == 1
        (notice,) = self.notices(api)
        assert notice["booking_id"] == booking["id"]
        assert notice["message_key"] == "notifications.lecture_cancelled"
        assert notice["params"] == {
            "spot": booking["spot_code"],
            "lecture": "Databases",
            "day": "07.10",
        }
        (release,) = notice["actions"]
        assert (release["method"], release["url"]) == ("DELETE", f"/api/bookings/{booking['id']}")
        # Only once, also when the cancellation is repeated.
        assert api.post(url, json={}).json()["notified"] == 0
        assert len(self.notices(api)) == 1
        # Releasing answers it.
        assert api.delete(f"/api/bookings/{booking['id']}", headers=auth(1)).status_code == 200
        assert self.notices(api)[0]["actions"] == []

    def test_other_days_and_other_lectures_leave_the_booking_alone(self, api):
        lecture, _ = self.book_for(api)
        url = f"/api/dev/lectures/{lecture['id']}/cancel"
        assert api.post(url, json={"day": "2026-10-14"}).json()["notified"] == 0
        other = add(api, start_time="15:00", end_time="16:20", title="Other").json()
        assert api.post(f"/api/dev/lectures/{other['id']}/cancel", json={}).json()["notified"] == 0
        assert self.notices(api) == []

    def test_the_background_job_notices_cancellations(self, api, db, session_factory, clock):
        lecture, booking = self.book_for(api)
        source = MockDataSource(session_factory)
        settings = get_settings()
        assert run_due_jobs(db, clock.now(), settings, source).lecture_notices == 0
        source.set_cancelled(lecture["id"], WEDNESDAY, True)
        assert run_due_jobs(db, clock.now(), settings).lecture_notices == 0  # no timetable
        assert run_due_jobs(db, clock.now(), settings, source).lecture_notices == 1
        assert run_due_jobs(db, clock.now(), settings, source).lecture_notices == 0
        notice = db.query(Notification).one()
        assert notice.type == NotificationType.LECTURE_CANCELLED
        assert notice.booking_id == booking["id"]

    def test_bad_cancellations(self, api):
        lecture = add(api).json()
        url = f"/api/dev/lectures/{lecture['id']}/cancel"
        assert_error(api.post(url, json={"day": "2026-10-08"}), 422, "errors.validation")
        assert_error(
            api.post("/api/dev/lectures/999/cancel", json={}), 404, "errors.lecture_not_found"
        )
