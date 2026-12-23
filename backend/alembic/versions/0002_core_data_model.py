"""core data model

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20 18:25:52.235398
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(length=200), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column(
            "role",
            sa.Enum("student", "staff", "disabled", "admin", name="user_role"),
            nullable=False,
        ),
        sa.Column("plate_number", sa.String(length=9), nullable=False),
        sa.Column("trust_score", sa.Integer(), server_default=sa.text("100"), nullable=False),
        sa.Column("driver_cluster", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "plate_number ~ '^[A-Z]{2}-[0-9]{3}-[A-Z]{2}$'", name="ck_users_plate_number"
        ),
        sa.CheckConstraint("trust_score BETWEEN 0 AND 150", name="ck_users_trust_score"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("plate_number"),
    )
    op.create_table(
        "zones",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=1), nullable=False),
        sa.Column("name_ka", sa.String(length=100), nullable=False),
        sa.Column("name_en", sa.String(length=100), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("entrance_distance_m", sa.Float(), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.CheckConstraint("capacity >= 0", name="ck_zones_capacity"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "lectures",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column(
            "cancelled_dates", sa.ARRAY(sa.Date()), server_default=sa.text("'{}'"), nullable=False
        ),
        sa.CheckConstraint("end_time > start_time", name="ck_lectures_times"),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_lectures_weekday"),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_lectures_user_id"), "lectures", ["user_id"], unique=False)
    op.create_table(
        "spots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("zone_id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=10), nullable=False),
        sa.Column(
            "type", sa.Enum("regular", "disabled", "staff", "ev", name="spot_type"), nullable=False
        ),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.ForeignKeyConstraint(
            ["zone_id"],
            ["zones.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(op.f("ix_spots_zone_id"), "spots", ["zone_id"], unique=False)
    op.create_table(
        "bookings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("spot_id", sa.Integer(), nullable=False),
        sa.Column("period", postgresql.TSTZRANGE(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "booked", "checked_in", "checked_out", "cancelled", "no_show", name="booking_status"
            ),
            server_default=sa.text("'booked'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("checked_in_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("checked_out_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "check_in_method",
            sa.Enum("qr", "button", "plate", "geofence", name="check_in_method"),
            nullable=True,
        ),
        postgresql.ExcludeConstraint(
            (sa.column("spot_id"), "="),
            (sa.column("period"), "&&"),
            where=sa.text("status IN ('booked', 'checked_in')"),
            using="gist",
            name="ex_bookings_spot_period",
        ),
        sa.CheckConstraint(
            "NOT isempty(period) AND NOT lower_inf(period) AND NOT upper_inf(period)",
            name="ck_bookings_period",
        ),
        sa.ForeignKeyConstraint(
            ["spot_id"],
            ["spots.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_bookings_period", "bookings", ["period"], unique=False, postgresql_using="gist"
    )
    op.create_index(op.f("ix_bookings_spot_id"), "bookings", ["spot_id"], unique=False)
    op.create_index(op.f("ix_bookings_user_id"), "bookings", ["user_id"], unique=False)
    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("spot_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column(
            "type",
            sa.Enum("enter", "exit", "leaving_soon", "no_show", "cancel", name="event_type"),
            nullable=False,
        ),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "meta",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["spot_id"],
            ["spots.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_events_spot_id_timestamp", "events", ["spot_id", "timestamp"], unique=False)
    op.create_index(op.f("ix_events_timestamp"), "events", ["timestamp"], unique=False)
    op.create_index(op.f("ix_events_user_id"), "events", ["user_id"], unique=False)
    op.create_table(
        "graph_nodes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column(
            "type",
            sa.Enum("entrance", "intersection", "spot", name="graph_node_type"),
            nullable=False,
        ),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("spot_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("(type = 'spot') = (spot_id IS NOT NULL)", name="ck_graph_nodes_spot"),
        sa.ForeignKeyConstraint(
            ["spot_id"],
            ["spots.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("spot_id"),
    )
    op.create_table(
        "graph_edges",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("from_node_id", sa.Integer(), nullable=False),
        sa.Column("to_node_id", sa.Integer(), nullable=False),
        sa.Column("length_m", sa.Float(), nullable=False),
        sa.CheckConstraint("from_node_id <> to_node_id", name="ck_graph_edges_no_loop"),
        sa.CheckConstraint("length_m > 0", name="ck_graph_edges_length"),
        sa.ForeignKeyConstraint(
            ["from_node_id"],
            ["graph_nodes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["to_node_id"],
            ["graph_nodes.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("from_node_id", "to_node_id", name="uq_graph_edges_from_to"),
    )
    op.create_index(op.f("ix_graph_edges_to_node_id"), "graph_edges", ["to_node_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_graph_edges_to_node_id"), table_name="graph_edges")
    op.drop_table("graph_edges")
    op.drop_table("graph_nodes")
    op.drop_index(op.f("ix_events_user_id"), table_name="events")
    op.drop_index(op.f("ix_events_timestamp"), table_name="events")
    op.drop_index("ix_events_spot_id_timestamp", table_name="events")
    op.drop_table("events")
    op.drop_index(op.f("ix_bookings_user_id"), table_name="bookings")
    op.drop_index(op.f("ix_bookings_spot_id"), table_name="bookings")
    op.drop_index("ix_bookings_period", table_name="bookings", postgresql_using="gist")
    op.drop_table("bookings")
    op.drop_index(op.f("ix_spots_zone_id"), table_name="spots")
    op.drop_table("spots")
    op.drop_index(op.f("ix_lectures_user_id"), table_name="lectures")
    op.drop_table("lectures")
    op.drop_table("zones")
    op.drop_table("users")
    # Dropping a table keeps its enum types.
    for enum_name in (
        "graph_node_type",
        "event_type",
        "check_in_method",
        "booking_status",
        "spot_type",
        "user_role",
    ):
        op.execute(f"DROP TYPE {enum_name}")
