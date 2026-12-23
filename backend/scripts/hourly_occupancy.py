"""Print the occupancy of one day, overall and per zone: ``make occupancy``.

Defaults to the virtual clock's day, which in dev mode is the last workday of the seeded
history. Another day: ``uv run python -m scripts.hourly_occupancy 2026-11-04``
"""

import argparse
from collections import Counter
from datetime import date, datetime, time, timedelta

from sqlalchemy import select

from app.core.clock import get_clock
from app.core.db import SessionLocal
from app.datasources import SpotStatus, get_data_source
from app.models import Zone

PARKED = (SpotStatus.OCCUPIED, SpotStatus.LEAVING_SOON)


def main() -> None:
    clock = get_clock()
    parser = argparse.ArgumentParser(description="Print the occupancy of one day per zone.")
    parser.add_argument("day", nargs="?", type=date.fromisoformat, default=clock.now().date())
    parser.add_argument("--step", type=int, default=30, help="minutes between rows (default 30)")
    args = parser.parse_args()
    if args.step < 1:
        parser.error("--step must be at least 1")

    with SessionLocal() as session:
        zones = session.scalars(select(Zone).order_by(Zone.entrance_distance_m)).all()
    if not zones:
        raise SystemExit("No zones in the database. Run `make seed` first.")

    print(f"{args.day:%A %Y-%m-%d}: share of spots with a car on them, nearest zone first")
    print("  zone            " + "".join(f"{z.code:>6}" for z in zones))
    print("  distance, m     " + "".join(f"{z.entrance_distance_m:>6.0f}" for z in zones))
    print("  time  cars   all")
    source = get_data_source()
    at = datetime.combine(args.day, time(8), tzinfo=clock.tz)
    end = datetime.combine(args.day, time(20), tzinfo=clock.tz)
    peak_cars, peak_at = -1, at
    while at <= end:
        snapshot = source.get_current_occupancy(at)
        total = Counter(s.zone_code for s in snapshot.spots)
        parked = Counter(s.zone_code for s in snapshot.spots if s.status in PARKED)
        cars = snapshot.cars_parked
        shares = "".join(f"{parked[z.code] / max(total[z.code], 1):>6.0%}" for z in zones)
        print(f" {at:%H:%M} {cars:>5} {cars / max(len(snapshot.spots), 1):>5.0%}{shares}")
        if cars > peak_cars:
            peak_cars, peak_at = cars, at
        at += timedelta(minutes=args.step)
    print(f"Peak: {peak_cars} cars at {peak_at:%H:%M}")


if __name__ == "__main__":
    main()
