"""ORM models: layout, people, bookings, events, timetable, road graph, tariffs, payments,
runtime settings and the audit log."""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB, TSTZRANGE, ExcludeConstraint, Range
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class SpotType(StrEnum):
    REGULAR = "regular"
    VIP = "vip"
    DISABLED = "disabled"
    STAFF = "staff"
    EV = "ev"


class UserRole(StrEnum):
    STUDENT = "student"
    STAFF = "staff"
    DISABLED = "disabled"
    ADMIN = "admin"


class BookingStatus(StrEnum):
    BOOKED = "booked"
    CHECKED_IN = "checked_in"
    CHECKED_OUT = "checked_out"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


#: A booking in one of these states holds its spot.
LIVE_STATUSES = (BookingStatus.BOOKED, BookingStatus.CHECKED_IN)


class NotificationType(StrEnum):
    CHECK_IN_REMINDER = "check_in_reminder"
    #: A lecture that a booking was made for was cancelled: release the spot?
    LECTURE_CANCELLED = "lecture_cancelled"


class CheckInMethod(StrEnum):
    QR = "qr"
    BUTTON = "button"
    PLATE = "plate"
    GEOFENCE = "geofence"
    #: By an admin, on behalf of the driver.
    ADMIN = "admin"


class EventType(StrEnum):
    ENTER = "enter"
    EXIT = "exit"
    LEAVING_SOON = "leaving_soon"
    NO_SHOW = "no_show"
    CANCEL = "cancel"


class PaymentStatus(StrEnum):
    """Payments are never real: there is no card processing behind them."""

    SIMULATED_PAID = "simulated_paid"
    SIMULATED_REFUNDED = "simulated_refunded"


class CampusFeatureKind(StrEnum):
    #: Campus roads that cars use to reach the lots.
    ROAD = "road"
    #: Public streets around the campus; drawn, but not part of the search graph.
    STREET = "street"
    BUILDING = "building"
    ENTRANCE = "entrance"


class GraphNodeType(StrEnum):
    ENTRANCE = "entrance"
    INTERSECTION = "intersection"
    SPOT = "spot"


def _pg_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """Native Postgres enum storing the lowercase values, not the Python member names."""
    return SAEnum(enum_cls, name=name, values_callable=lambda e: [m.value for m in e])


TimestampTZ = DateTime(timezone=True)
#: Amounts in GEL (lari).
Money = Numeric(10, 2)


#: A polygon or polyline in campus meters: [[x, y], ...].
Points = list[list[float]]


class Lot(Base):
    """A parking lot of the campus. Its sections are the rows of ``zones``."""

    __tablename__ = "lots"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(3), unique=True)
    name_ka: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    outline: Mapped[Points] = mapped_column(JSONB)
    #: Driving distance from the entrance to the nearest section.
    entrance_distance_m: Mapped[float] = mapped_column(Float)


class CampusFeature(Base):
    """Roads, buildings and the entrance, for drawing the campus map."""

    __tablename__ = "campus_features"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[CampusFeatureKind] = mapped_column(
        _pg_enum(CampusFeatureKind, "campus_feature_kind")
    )
    code: Mapped[str] = mapped_column(String(30), unique=True)
    name_ka: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    #: A polygon for buildings, a polyline for roads, one point for the entrance.
    points: Mapped[Points] = mapped_column(JSONB)
    #: Roads only.
    width_m: Mapped[float | None] = mapped_column(Float)


class Zone(Base):
    """A section of a lot: one aisle with its rows of spots."""

    __tablename__ = "zones"
    __table_args__ = (CheckConstraint("capacity >= 0", name="ck_zones_capacity"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    #: Null only before ``make seed`` has run on an old database.
    lot_id: Mapped[int | None] = mapped_column(ForeignKey("lots.id"), index=True)
    #: E.g. W1: the lot code and a number.
    code: Mapped[str] = mapped_column(String(4), unique=True)
    name_ka: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    #: Top-left corner on the map, in meters (y grows downwards).
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    #: Driving distance from the nearest entrance to the zone.
    entrance_distance_m: Mapped[float] = mapped_column(Float)
    capacity: Mapped[int]
    #: Around the aisle and its spots.
    outline: Mapped[Points] = mapped_column(JSONB, default=list, server_default=text("'[]'"))


class Spot(Base):
    __tablename__ = "spots"

    id: Mapped[int] = mapped_column(primary_key=True)
    zone_id: Mapped[int] = mapped_column(ForeignKey("zones.id"), index=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)
    type: Mapped[SpotType] = mapped_column(_pg_enum(SpotType, "spot_type"))
    #: Center of the spot on the map, in meters.
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    #: Walking distance to the door of the main university building.
    walk_m: Mapped[float] = mapped_column(Float, default=0, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(default=True, server_default=text("true"))


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("trust_score BETWEEN 0 AND 150", name="ck_users_trust_score"),
        CheckConstraint(
            "plate_number ~ '^[A-Z]{2}-[0-9]{3}-[A-Z]{2}$'", name="ck_users_plate_number"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    full_name: Mapped[str] = mapped_column(String(200))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    role: Mapped[UserRole] = mapped_column(_pg_enum(UserRole, "user_role"))
    plate_number: Mapped[str] = mapped_column(String(9), unique=True)
    trust_score: Mapped[int] = mapped_column(default=100, server_default=text("100"))
    is_vip_member: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    #: bcrypt; only the demo users have one.
    password_hash: Mapped[str | None] = mapped_column(String(60))
    #: Filled in later by the clustering module.
    driver_cluster: Mapped[int | None]


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        # No two live bookings may overlap on the same spot.
        ExcludeConstraint(
            ("spot_id", "="),
            ("period", "&&"),
            using="gist",
            where=text("status IN ('booked', 'checked_in')"),
            name="ex_bookings_spot_period",
        ),
        # Empty ranges overlap nothing, so they would slip past the exclusion constraint.
        CheckConstraint(
            "NOT isempty(period) AND NOT lower_inf(period) AND NOT upper_inf(period)",
            name="ck_bookings_period",
        ),
        Index("ix_bookings_period", "period", postgresql_using="gist"),
        # Keeps the background jobs cheap: few bookings are live at any moment.
        Index(
            "ix_bookings_live",
            "status",
            postgresql_where=text("status IN ('booked', 'checked_in')"),
        ),
        # The punctuality statistics look up the check-ins of one day.
        Index("ix_bookings_checked_in_at", "checked_in_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    spot_id: Mapped[int] = mapped_column(ForeignKey("spots.id"), index=True)
    #: Half-open interval [start, end), so back-to-back bookings are allowed.
    period: Mapped[Range[datetime]] = mapped_column(TSTZRANGE)
    status: Mapped[BookingStatus] = mapped_column(
        _pg_enum(BookingStatus, "booking_status"),
        default=BookingStatus.BOOKED,
        server_default=text("'booked'"),
    )
    #: Application code should set this from the virtual clock.
    created_at: Mapped[datetime] = mapped_column(TimestampTZ, server_default=func.now())
    checked_in_at: Mapped[datetime | None] = mapped_column(TimestampTZ)
    checked_out_at: Mapped[datetime | None] = mapped_column(TimestampTZ)
    check_in_method: Mapped[CheckInMethod | None] = mapped_column(
        _pg_enum(CheckInMethod, "check_in_method")
    )
    #: The booking becomes a no-show at this moment. Extending it moves the deadline.
    check_in_deadline: Mapped[datetime | None] = mapped_column(TimestampTZ)
    reminder_sent_at: Mapped[datetime | None] = mapped_column(TimestampTZ)
    #: Check-in minus the booked start, in minutes: negative = early. Set at check-in.
    arrival_delta_minutes: Mapped[int | None]
    #: Check-out minus the booked end, in minutes: positive = overstayed. Set at check-out.
    departure_delta_minutes: Mapped[int | None]
    #: What the booking costs in the end: the stay, a no-show fee, or 0 when cancelled.
    final_cost: Mapped[Decimal | None] = mapped_column(Money)
    #: How ``final_cost`` was computed (``app.services.pricing.Cost``), with the tariffs of then.
    cost_breakdown: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class Payment(Base):
    """A simulated payment. No card data is ever stored, not even the last digits."""

    __tablename__ = "payments"
    __table_args__ = (CheckConstraint("amount > 0", name="ck_payments_amount"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    #: Always positive; a refund has the status ``simulated_refunded``.
    amount: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[PaymentStatus] = mapped_column(_pg_enum(PaymentStatus, "payment_status"))
    #: Paid when booking, before the stay.
    is_prepayment: Mapped[bool] = mapped_column(default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(TimestampTZ)


class Tariff(Base):
    """One time band of the price list, e.g. regular spots on workdays 08:00-12:00.

    Times are local (Asia/Tbilisi). A band with ``end_time <= start_time`` runs past midnight
    into the next day, e.g. 22:00-08:00; it belongs to the weekday on which it starts.
    """

    __tablename__ = "tariffs"
    __table_args__ = (
        CheckConstraint("price_per_hour >= 0", name="ck_tariffs_price"),
        CheckConstraint("free_minutes >= 0", name="ck_tariffs_free_minutes"),
        CheckConstraint("cardinality(weekdays) > 0", name="ck_tariffs_weekdays"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    spot_type: Mapped[SpotType] = mapped_column(_pg_enum(SpotType, "spot_type"), index=True)
    #: 0 = Monday ... 6 = Sunday.
    weekdays: Mapped[list[int]] = mapped_column(ARRAY(SmallInteger))
    #: peak, day, evening, night, ...; translated in the frontend (``tariffs.bands.*``).
    band: Mapped[str] = mapped_column(String(20))
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    price_per_hour: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    #: The first minutes of a stay that starts in this band cost nothing.
    free_minutes: Mapped[int] = mapped_column(default=0, server_default=text("0"))


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (Index("ix_events_spot_id_timestamp", "spot_id", "timestamp"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    spot_id: Mapped[int] = mapped_column(ForeignKey("spots.id"))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    type: Mapped[EventType] = mapped_column(_pg_enum(EventType, "event_type"))
    timestamp: Mapped[datetime] = mapped_column(TimestampTZ, index=True)
    #: ``booking_id`` for events of a booking; ``walk_in``/``plate`` for walk-in parkers.
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'"))


class Notification(Base):
    """A message for a user. The text is an i18n key derived from ``type``."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"), index=True)
    type: Mapped[NotificationType] = mapped_column(_pg_enum(NotificationType, "notification_type"))
    created_at: Mapped[datetime] = mapped_column(TimestampTZ)
    read_at: Mapped[datetime | None] = mapped_column(TimestampTZ)
    #: ``lecture_id``, ``day`` and ``title`` for ``lecture_cancelled``.
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default=text("'{}'"))


class Lecture(Base):
    __tablename__ = "lectures"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_lectures_weekday"),
        CheckConstraint("end_time > start_time", name="ck_lectures_times"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    #: 0 = Monday ... 6 = Sunday, as in ``date.weekday()``.
    weekday: Mapped[int] = mapped_column(SmallInteger)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    title: Mapped[str] = mapped_column(Text)
    cancelled_dates: Mapped[list[date]] = mapped_column(
        ARRAY(Date), default=list, server_default=text("'{}'")
    )


class GraphNode(Base):
    __tablename__ = "graph_nodes"
    __table_args__ = (
        CheckConstraint("(type = 'spot') = (spot_id IS NOT NULL)", name="ck_graph_nodes_spot"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    type: Mapped[GraphNodeType] = mapped_column(_pg_enum(GraphNodeType, "graph_node_type"))
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    spot_id: Mapped[int | None] = mapped_column(ForeignKey("spots.id"), unique=True)


class GraphEdge(Base):
    """A two-way road segment, stored once; traverse it in both directions."""

    __tablename__ = "graph_edges"
    __table_args__ = (
        UniqueConstraint("from_node_id", "to_node_id", name="uq_graph_edges_from_to"),
        CheckConstraint("from_node_id <> to_node_id", name="ck_graph_edges_no_loop"),
        CheckConstraint("length_m > 0", name="ck_graph_edges_length"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    from_node_id: Mapped[int] = mapped_column(ForeignKey("graph_nodes.id"))
    to_node_id: Mapped[int] = mapped_column(ForeignKey("graph_nodes.id"), index=True)
    length_m: Mapped[float] = mapped_column(Float)


class AppSetting(Base):
    """Something an admin changed at runtime, or the state of a running simulation."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(TimestampTZ)
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class AuditAction(StrEnum):
    """What an admin did; the life of a booking itself comes from its events and payments."""

    CHECK_IN = "check_in"
    CHECK_OUT = "check_out"
    CANCEL = "cancel"
    TRUST = "trust"
    SPOT = "spot"
    SETTINGS = "settings"
    KNOWLEDGE = "knowledge"
    TARIFFS = "tariffs"


class AuditEntry(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(TimestampTZ, index=True)
    #: The admin; null for the simulation.
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(40))
    booking_id: Mapped[int | None] = mapped_column(ForeignKey("bookings.id"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    spot_id: Mapped[int | None] = mapped_column(ForeignKey("spots.id"))
    #: E.g. the reason and the scores before and after.
    details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'")
    )
