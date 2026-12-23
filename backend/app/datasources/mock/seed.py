"""Fill the database with synthetic data: ``make seed``.

Replaces the contents of every parking table, including bookings made in the app.
"""

import sys
from dataclasses import asdict
from typing import Any

from sqlalchemy import func, insert, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.db import Base, SessionLocal, check_database
from app.core.security import hash_password
from app.datasources.mock.config import DEFAULT_CONFIG, MockConfig
from app.datasources.mock.generator import generate
from app.models import (
    AppSetting,
    AuditEntry,
    Booking,
    CampusFeature,
    Event,
    GraphEdge,
    GraphNode,
    Lecture,
    Lot,
    Notification,
    Payment,
    Spot,
    Tariff,
    User,
    Zone,
)
from app.services.tariffs import charges_of


def add_demo_users(session: Session, config: MockConfig = DEFAULT_CONFIG) -> int:
    """Add the accounts of the login page that are missing; returns how many were added."""
    known = set(session.scalars(select(User.email)))
    missing = [user for user in config.demo_users if user.email not in known]
    for user in missing:
        fields = asdict(user)
        password_hash = hash_password(fields.pop("password"))
        session.add(User(**fields, password_hash=password_hash))
    session.flush()
    return len(missing)


def seed(
    session: Session, config: MockConfig = DEFAULT_CONFIG, settings: Settings | None = None
) -> dict[str, int]:
    """Replace all data in one transaction and return the row count per table.

    The tariffs go back to the defaults too, because the seeded costs were computed with them.
    """
    data = generate(config, charges=charges_of(settings or get_settings()))
    # Parents before children, so foreign keys are satisfied.
    tables: list[tuple[type[Base], list[dict[str, Any]]]] = [
        (Lot, data.lots),
        (Zone, data.zones),
        (Spot, data.spots),
        (GraphNode, data.graph_nodes),
        (GraphEdge, data.graph_edges),
        (User, data.users),
        (Lecture, data.lectures),
        (Booking, data.bookings),
        (Event, data.events),
        (Tariff, data.tariffs),
        (CampusFeature, data.campus_features),
        (Payment, data.payments),
        (Notification, []),  # only emptied
        # What admins changed and a simulation snapshot: they name rows that are gone.
        (AuditEntry, []),
        (AppSetting, []),
    ]
    names = ", ".join(model.__tablename__ for model, _ in tables)
    session.execute(text(f"TRUNCATE {names} RESTART IDENTITY"))
    for model, rows in tables:
        if not rows:
            continue
        # RETURNING makes SQLAlchemy send ~1000 rows per statement instead of one by one. Use
        # the Core table: ORM inserts split the batch wherever the set of NULL columns changes.
        table = model.__table__
        session.execute(insert(table).returning(table.c.id), rows).all()
        # Rows carry explicit ids 1..n, so move the sequence past them.
        sequence = func.pg_get_serial_sequence(model.__tablename__, "id")
        session.execute(select(func.setval(sequence, len(rows))))
    counts = {model.__tablename__: len(rows) for model, rows in tables}
    counts["users"] += add_demo_users(session, config)
    session.commit()
    return counts


def main() -> None:
    if not get_settings().is_dev:
        raise SystemExit("Refusing to seed: this erases all data and APP_ENV is not 'dev'.")
    if not check_database():
        raise SystemExit("Database is unavailable. Run `docker compose up -d db` first.")
    if "--demo-users" in sys.argv:  # keeps all data
        with SessionLocal() as session:
            print(f"Added {add_demo_users(session)} demo users")
            session.commit()
        return
    with SessionLocal() as session:
        counts = seed(session)
    print(f"Seeded history from {DEFAULT_CONFIG.history_start} up to {DEFAULT_CONFIG.history_end}")
    for table, count in counts.items():
        print(f"  {table:<12} {count:>7}")


if __name__ == "__main__":
    main()
