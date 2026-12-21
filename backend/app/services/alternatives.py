"""Which spots can be booked, and the nearest one instead of a spot that is taken."""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from math import hypot

from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import Range
from sqlalchemy.orm import Session

from app.ai.logic import allowed_spot_types
from app.core.errors import AppError, ErrorKey
from app.core.explanation import Explanation
from app.datasources import DataSource, SpotStatus
from app.models import LIVE_STATUSES, Booking, Spot, SpotType, User, UserRole


@dataclass(frozen=True)
class Alternative:
    spot: Spot
    distance_m: float
    explanation: Explanation


def bookable_spots(
    session: Session, source: DataSource, role: UserRole, start: datetime, end: datetime
) -> list[Spot]:
    """Spots that are free at ``start`` and that this role may book for all of [start, end)."""
    return open_spots(session, source, allowed_spot_types(role), start, end)


def open_spots(
    session: Session,
    source: DataSource,
    types: Collection[SpotType],
    start: datetime,
    end: datetime,
) -> list[Spot]:
    """Spots of these types that are free at ``start`` and stay free for all of [start, end)."""
    booked = exists().where(
        Booking.spot_id == Spot.id,
        Booking.status.in_(LIVE_STATUSES),
        Booking.period.op("&&")(Range(start, end, bounds="[)")),
    )
    spots = session.scalars(select(Spot).where(Spot.is_active, Spot.type.in_(types), ~booked)).all()
    # End our transaction: the source may need a database connection of its own.
    session.commit()

    # Also drops spots with a car whose driver overstayed.
    free_at_start = {
        s.spot_id for s in source.get_current_occupancy(start).spots if s.status == SpotStatus.FREE
    }
    available = source.find_available_spots(
        [s.id for s in spots if s.id in free_at_start], start, end
    )
    return [s for s in spots if s.id in available]


def nearest_free_spot(
    session: Session, source: DataSource, user: User, spot_id: int, start: datetime, end: datetime
) -> Alternative:
    """Straight-line distance; only spots this user may book for the whole period."""
    wanted = session.get(Spot, spot_id)
    if wanted is None:
        raise AppError(404, ErrorKey.SPOT_NOT_FOUND)
    candidates = [
        s for s in bookable_spots(session, source, user.role, start, end) if s.id != spot_id
    ]
    if not candidates:
        raise AppError(404, ErrorKey.NO_FREE_SPOT)

    def distance(spot: Spot) -> float:
        return hypot(spot.x - wanted.x, spot.y - wanted.y)

    best = min(candidates, key=lambda s: (distance(s), s.id))
    meters = round(distance(best))
    return Alternative(
        spot=best,
        distance_m=distance(best),
        explanation=Explanation(
            ka=f"{best.code} უახლოესი ადგილია ({meters} მ), რომელიც მთელი ამ დროით თავისუფალია.",
            en=f"{best.code} is the nearest spot ({meters} m away) that is free the whole time.",
        ),
    )
