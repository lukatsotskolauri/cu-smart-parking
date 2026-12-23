"""notify about cancelled lectures

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-22 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TYPE notification_type ADD VALUE IF NOT EXISTS 'lecture_cancelled'")
    # Which lecture on which day, for the text and to notify only once.
    op.add_column(
        "notifications",
        sa.Column("meta", JSONB, nullable=False, server_default=sa.text("'{}'")),
    )


def downgrade() -> None:
    op.execute("DELETE FROM notifications WHERE type = 'lecture_cancelled'")
    op.drop_column("notifications", "meta")
    # PostgreSQL cannot drop a value of an enum; an unused one does no harm.
