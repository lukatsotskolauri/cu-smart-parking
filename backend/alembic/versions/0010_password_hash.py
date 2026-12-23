"""password hashes for the login page

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-23 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(60), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "password_hash")
