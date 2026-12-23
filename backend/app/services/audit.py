"""The audit log: what admins did, and the life of every booking made in the app.

A booking's own steps (made, checked in, out, cancelled, no-show, paid) already live in
``bookings``, ``events`` and ``payments``; only admin actions get rows of their own.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy import String, cast, select
from sqlalchemy.orm import Session

from app.models import (
    AuditEntry,
    Booking,
    Event,
    EventType,
    Payment,
    PaymentStatus,
    Spot,
    User,
)


def record(
    session: Session,
    action: str,
    at: datetime,
    actor: User | None,
    *,
    booking: Booking | None = None,
    user_id: int | None = None,
    spot_id: int | None = None,
    **details: Any,
) -> None:
    session.add(
        AuditEntry(
            at=at,
            actor_id=actor.id if actor else None,
            action=action,
            booking_id=booking.id if booking else None,
            user_id=user_id if user_id is not None else (booking.user_id if booking else None),
            spot_id=spot_id if spot_id is not None else (booking.spot_id if booking else None),
            details=details,
        )
    )


@dataclass(frozen=True)
class Line:
    """One line of the log, newest first."""

    at: datetime
    #: booked, check_in, check_out, cancel, no_show, leaving_soon, payment, refund, or an
    #: admin action (``admin_`` + ``AuditAction``).
    kind: str
    booking_id: int | None
    user: str | None
    spot: str | None
    #: The admin who did it.
    actor: str | None = None
    details: dict[str, Any] = field(default_factory=dict)


EVENT_KINDS = {
    EventType.ENTER: "check_in",
    EventType.EXIT: "check_out",
    EventType.CANCEL: "cancel",
    EventType.NO_SHOW: "no_show",
    EventType.LEAVING_SOON: "leaving_soon",
}


def audit_log(
    session: Session,
    now: datetime,
    *,
    booking_id: int | None = None,
    user_id: int | None = None,
    limit: int = 100,
) -> list[Line]:
    """Up to now on the virtual clock: the mock history holds the future of the demo day.

    Only bookings made in the app (they have a check-in deadline) are in it, not the history.
    """
    names = dict(session.execute(select(User.id, User.full_name)).all())
    codes = dict(session.execute(select(Spot.id, Spot.code)).all())

    def booking_filter(query, column=Booking.id):
        if booking_id is not None:
            query = query.where(column == booking_id)
        if user_id is not None:
            query = query.where(Booking.user_id == user_id)
        return query.where(Booking.check_in_deadline.is_not(None))

    lines: list[Line] = []
    booked = booking_filter(
        select(Booking).where(Booking.created_at <= now).order_by(Booking.created_at.desc())
    ).limit(limit)
    for b in session.scalars(booked):
        lines.append(
            Line(
                b.created_at,
                "booked",
                b.id,
                names.get(b.user_id),
                codes.get(b.spot_id),
                details={"start": b.period.lower.isoformat(), "end": b.period.upper.isoformat()},
            )
        )

    events = booking_filter(
        select(Event, Booking)
        .join(Booking, cast(Booking.id, String) == Event.meta["booking_id"].astext)
        .where(Event.timestamp <= now)
        .order_by(Event.timestamp.desc())
    ).limit(limit)
    for event, b in session.execute(events):
        details = {}
        if event.type == EventType.LEAVING_SOON and "leaving_at" in event.meta:
            details["leaving_at"] = event.meta["leaving_at"]
        if event.meta.get("auto"):
            details["auto"] = True
        lines.append(
            Line(
                event.timestamp,
                EVENT_KINDS[event.type],
                b.id,
                names.get(b.user_id),
                codes.get(b.spot_id),
                details=details,
            )
        )

    paid = booking_filter(
        select(Payment, Booking)
        .join(Booking, Booking.id == Payment.booking_id)
        .where(Payment.created_at <= now)
        .order_by(Payment.created_at.desc())
    ).limit(limit)
    for payment, b in session.execute(paid):
        lines.append(
            Line(
                payment.created_at,
                "refund" if payment.status == PaymentStatus.SIMULATED_REFUNDED else "payment",
                b.id,
                names.get(b.user_id),
                codes.get(b.spot_id),
                details={"amount": str(payment.amount), "prepayment": payment.is_prepayment},
            )
        )

    admin = select(AuditEntry).where(AuditEntry.at <= now).order_by(AuditEntry.at.desc())
    if booking_id is not None:
        admin = admin.where(AuditEntry.booking_id == booking_id)
    if user_id is not None:
        admin = admin.where(AuditEntry.user_id == user_id)
    for entry in session.scalars(admin.limit(limit)):
        lines.append(
            Line(
                entry.at,
                f"admin_{entry.action}",
                entry.booking_id,
                names.get(entry.user_id) if entry.user_id else None,
                codes.get(entry.spot_id) if entry.spot_id else None,
                actor=names.get(entry.actor_id) if entry.actor_id else None,
                details=entry.details,
            )
        )

    lines.sort(key=lambda line: line.at, reverse=True)
    return lines[:limit]
