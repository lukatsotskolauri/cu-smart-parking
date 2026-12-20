"""Seed the database with mock data.

Placeholder for the mock phase: no domain tables exist yet. Once models are added,
generate synthetic data here (through the DataSource interface) and insert it.
"""

from app.core.db import check_database


def main() -> None:
    if not check_database():
        raise SystemExit("Database is unavailable — run `docker compose up -d db` first.")
    print("Nothing to seed yet (no domain models).")


if __name__ == "__main__":
    main()
