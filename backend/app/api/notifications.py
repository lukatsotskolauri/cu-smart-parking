from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.clock import VirtualClock, get_clock
from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.errors import error_responses
from app.core.security import CurrentUser
from app.models import Booking, BookingStatus, Notification, NotificationType, Spot

router = APIRouter(prefix="/notifications", tags=["notifications"], responses=error_responses(401))


class NotificationAction(BaseModel):
    """A button: call ``method url`` with ``body``."""

    label_key: str = Field(description="i18n key")
    method: Literal["POST", "DELETE"]
    url: str
    body: dict[str, Any] | None = None


class NotificationOut(BaseModel):
    id: int
    type: NotificationType
    booking_id: int
    message_key: str = Field(description="i18n key")
    params: dict[str, Any] = Field(description="Values for the message")
    created_at: datetime
    read: bool
    actions: list[NotificationAction] = Field(description="Empty once the booking has moved on")


class ReadRequest(BaseModel):
    up_to_id: int = Field(description="Newest notification the user has seen")


class ReadResponse(BaseModel):
    updated: int


def _reminder_actions(booking_id: int, extend_minutes: int) -> list[NotificationAction]:
    url = f"/api/bookings/{booking_id}"
    return [
        NotificationAction(
            label_key="notifications.actions.extend",
            method="POST",
            url=f"{url}/extend",
            body={"minutes": extend_minutes},
        ),
        NotificationAction(label_key="notifications.actions.release", method="DELETE", url=url),
    ]


@router.get("/me", response_model=list[NotificationOut])
def my_notifications(
    user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[NotificationOut]:
    """Own notifications, newest first."""
    rows = session.execute(
        select(Notification, Booking, Spot.code)
        .join(Booking, Booking.id == Notification.booking_id)
        .join(Spot, Spot.id == Booking.spot_id)
        .where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(limit)
    )
    return [
        NotificationOut(
            id=n.id,
            type=n.type,
            booking_id=n.booking_id,
            message_key=f"notifications.{n.type.value}",
            params=_params(n, spot_code),
            created_at=n.created_at.astimezone(clock.tz),
            read=n.read_at is not None,
            actions=_actions(n, booking, settings),
        )
        for n, booking, spot_code in rows
    ]


def _params(n: Notification, spot_code: str) -> dict[str, Any]:
    if n.type == NotificationType.LECTURE_CANCELLED:
        day = date.fromisoformat(n.meta["day"])
        return {"spot": spot_code, "lecture": n.meta.get("title", ""), "day": f"{day:%d.%m}"}
    return {"spot": spot_code}


def _actions(n: Notification, booking: Booking, settings: Settings) -> list[NotificationAction]:
    if booking.status != BookingStatus.BOOKED:
        return []
    if n.type == NotificationType.LECTURE_CANCELLED:
        url = f"/api/bookings/{booking.id}"
        return [
            NotificationAction(label_key="notifications.actions.release", method="DELETE", url=url)
        ]
    # An extension answers the reminder: it clears `reminder_sent_at`.
    if booking.reminder_sent_at == n.created_at:
        return _reminder_actions(n.booking_id, settings.reminder_extend_minutes)
    return []


@router.post("/me/read", response_model=ReadResponse)
def mark_as_read(
    body: ReadRequest,
    user: CurrentUser,
    session: Annotated[Session, Depends(get_session)],
    clock: Annotated[VirtualClock, Depends(get_clock)],
) -> ReadResponse:
    """Mark own notifications as read, except any that arrived after ``up_to_id``."""
    result = session.execute(
        update(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.id <= body.up_to_id,
            Notification.read_at.is_(None),
        )
        .values(read_at=clock.now())
    )
    session.commit()
    return ReadResponse(updated=result.rowcount)
