"""booking deadlines and notifications

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-20 19:09:45.875977
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("type", sa.Enum("check_in_reminder", name="notification_type"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["booking_id"],
            ["bookings.id"],
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_notifications_booking_id"), "notifications", ["booking_id"], unique=False
    )
    op.create_index(op.f("ix_notifications_user_id"), "notifications", ["user_id"], unique=False)
    op.add_column(
        "bookings", sa.Column("check_in_deadline", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "bookings", sa.Column("reminder_sent_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index(
        "ix_bookings_live",
        "bookings",
        ["status"],
        unique=False,
        postgresql_where=sa.text("status IN ('booked', 'checked_in')"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_bookings_live",
        table_name="bookings",
        postgresql_where=sa.text("status IN ('booked', 'checked_in')"),
    )
    op.drop_column("bookings", "reminder_sent_at")
    op.drop_column("bookings", "check_in_deadline")
    op.drop_index(op.f("ix_notifications_user_id"), table_name="notifications")
    op.drop_index(op.f("ix_notifications_booking_id"), table_name="notifications")
    op.drop_table("notifications")
    op.execute("DROP TYPE notification_type")
