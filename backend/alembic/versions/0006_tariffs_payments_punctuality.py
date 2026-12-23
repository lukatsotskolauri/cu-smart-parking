"""tariffs, simulated payments, punctuality and costs of bookings

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22 10:00:00
"""

from collections.abc import Sequence
from datetime import time

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

WORKDAYS = [0, 1, 2, 3, 4]
WEEKEND = [5, 6]

#: The price list at the time of this migration (``make seed`` writes the current defaults).
#: (spot type, weekdays, band, start, end, GEL per hour, free minutes)
DEFAULT_TARIFFS = [
    ("regular", WORKDAYS, "peak", time(8), time(12), "2.00", 15),
    ("regular", WORKDAYS, "day", time(12), time(17), "1.50", 15),
    ("regular", WORKDAYS, "evening", time(17), time(22), "1.00", 15),
    ("regular", WORKDAYS, "night", time(22), time(8), "0.50", 15),
    ("regular", WEEKEND, "day", time(8), time(22), "1.00", 15),
    ("regular", WEEKEND, "night", time(22), time(8), "0.50", 15),
    ("vip", WORKDAYS, "peak", time(8), time(12), "5.00", 0),
    ("vip", WORKDAYS, "day", time(12), time(17), "4.00", 0),
    ("vip", WORKDAYS, "evening", time(17), time(22), "3.00", 0),
    ("vip", WORKDAYS, "night", time(22), time(8), "1.50", 0),
    ("vip", WEEKEND, "day", time(8), time(22), "3.00", 0),
    ("vip", WEEKEND, "night", time(22), time(8), "1.50", 0),
]


def upgrade() -> None:
    # The value 'vip' of migration 0005 can only be used once its transaction is committed.
    with op.get_context().autocommit_block():
        pass
    spot_type = postgresql.ENUM(name="spot_type", create_type=False)
    tariffs = op.create_table(
        "tariffs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("spot_type", spot_type, nullable=False),
        sa.Column("weekdays", postgresql.ARRAY(sa.SmallInteger()), nullable=False),
        sa.Column("band", sa.String(length=20), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("price_per_hour", sa.Numeric(8, 2), nullable=False),
        sa.Column("free_minutes", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.CheckConstraint("price_per_hour >= 0", name="ck_tariffs_price"),
        sa.CheckConstraint("free_minutes >= 0", name="ck_tariffs_free_minutes"),
        sa.CheckConstraint("cardinality(weekdays) > 0", name="ck_tariffs_weekdays"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tariffs_spot_type", "tariffs", ["spot_type"])
    op.bulk_insert(
        tariffs,
        [
            {
                "spot_type": kind,
                "weekdays": days,
                "band": band,
                "start_time": start,
                "end_time": end,
                "price_per_hour": price,
                "free_minutes": free,
            }
            for kind, days, band, start, end, price, free in DEFAULT_TARIFFS
        ],
    )

    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(10, 2), nullable=False),
        sa.Column(
            "status",
            sa.Enum("simulated_paid", "simulated_refunded", name="payment_status"),
            nullable=False,
        ),
        sa.Column("is_prepayment", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_payments_amount"),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_payments_booking_id", "payments", ["booking_id"])
    op.create_index("ix_payments_user_id", "payments", ["user_id"])

    op.add_column("bookings", sa.Column("arrival_delta_minutes", sa.Integer(), nullable=True))
    op.add_column("bookings", sa.Column("departure_delta_minutes", sa.Integer(), nullable=True))
    op.add_column("bookings", sa.Column("final_cost", sa.Numeric(10, 2), nullable=True))
    op.add_column(
        "bookings",
        sa.Column("cost_breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    # The punctuality statistics look up the check-ins of one day.
    op.create_index("ix_bookings_checked_in_at", "bookings", ["checked_in_at"])


def downgrade() -> None:
    op.drop_index("ix_bookings_checked_in_at", table_name="bookings")
    for column in (
        "cost_breakdown",
        "final_cost",
        "departure_delta_minutes",
        "arrival_delta_minutes",
    ):
        op.drop_column("bookings", column)
    op.drop_index("ix_payments_user_id", table_name="payments")
    op.drop_index("ix_payments_booking_id", table_name="payments")
    op.drop_table("payments")
    op.execute("DROP TYPE payment_status")
    op.drop_index("ix_tariffs_spot_type", table_name="tariffs")
    op.drop_table("tariffs")
