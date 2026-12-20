from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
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
    actions: list[NotificationAction] = Field(description="Empty once the booking has moved on")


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
        select(Notification, Booking.status, Spot.code)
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
            params={"spot": spot_code},
            created_at=n.created_at.astimezone(clock.tz),
            actions=_reminder_actions(n.booking_id, settings.reminder_extend_minutes)
            if status == BookingStatus.BOOKED
            else [],
        )
        for n, status, spot_code in rows
    ]
