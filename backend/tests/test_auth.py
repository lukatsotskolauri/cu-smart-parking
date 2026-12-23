"""The login page: email and password, and what a role may open."""

import pytest

from app.datasources.mock.config import DEFAULT_CONFIG
from app.datasources.mock.seed import add_demo_users
from app.models import User, UserRole
from tests.test_bookings_api import assert_error

DEMO = {user.email: user for user in DEFAULT_CONFIG.demo_users}


@pytest.fixture
def login(api, db):
    add_demo_users(db)
    db.commit()
    return lambda email, password: api.post(
        "/api/auth/login", json={"email": email, "password": password}
    )


def test_every_demo_user_can_log_in(api, login):
    for user in DEMO.values():
        body = login(user.email.upper(), user.password).json()  # the case of an email is ignored
        me = api.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
        assert me.json() == body["user"]
        assert (me.json()["role"], me.json()["is_vip_member"]) == (user.role, user.is_vip_member)
        assert "password_hash" not in me.json()


def test_wrong_password_unknown_email_or_no_password_fail(login, db):
    db.add(
        User(
            full_name="1", email="user1@cu.example", role=UserRole.STUDENT, plate_number="AA-001-BB"
        )
    )
    db.commit()
    for email, password in [
        ("student@cu.example", "wrong"),
        ("nobody@cu.example", "student123"),
        ("user1@cu.example", ""),  # a generated driver has no password
        ("student@cu.example", "ა" * 72),  # longer than bcrypt reads
    ]:
        assert_error(login(email, password), 401, "errors.invalid_credentials")


def test_only_the_admin_opens_admin_endpoints(api, login):
    def dashboard(email):
        token = login(email, DEMO[email].password).json()["access_token"]
        return api.get("/api/admin/dashboard", headers={"Authorization": f"Bearer {token}"})

    assert_error(dashboard("student@cu.example"), 403, "errors.admin_only")
    assert dashboard("admin@cu.example").status_code == 200
