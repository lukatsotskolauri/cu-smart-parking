"""VIP spots and VIP members

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-21 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The new value cannot be used before this transaction ends; nothing here does.
    op.execute("ALTER TYPE spot_type ADD VALUE 'vip'")
    op.add_column(
        "users",
        sa.Column("is_vip_member", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "is_vip_member")
    # Postgres cannot remove a value from an enum, so the type is replaced.
    op.execute("ALTER TYPE spot_type RENAME TO spot_type_old")
    op.execute("CREATE TYPE spot_type AS ENUM ('regular', 'disabled', 'staff', 'ev')")
    op.execute(
        "ALTER TABLE spots ALTER COLUMN type TYPE spot_type "
        "USING (CASE type::text WHEN 'vip' THEN 'regular' ELSE type::text END)::spot_type"
    )
    op.execute("DROP TYPE spot_type_old")
