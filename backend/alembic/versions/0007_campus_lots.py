"""lots above zones, walking distances and the campus map

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22 19:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=3), nullable=False),
        sa.Column("name_ka", sa.String(length=100), nullable=False),
        sa.Column("name_en", sa.String(length=100), nullable=False),
        sa.Column("outline", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("entrance_distance_m", sa.Float(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_table(
        "campus_features",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum("road", "street", "building", "entrance", name="campus_feature_kind"),
            nullable=False,
        ),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("name_ka", sa.String(length=100), nullable=False),
        sa.Column("name_en", sa.String(length=100), nullable=False),
        sa.Column("points", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("width_m", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.alter_column("zones", "code", type_=sa.String(length=4), existing_nullable=False)
    op.add_column("zones", sa.Column("lot_id", sa.Integer(), nullable=True))
    op.create_foreign_key("zones_lot_id_fkey", "zones", "lots", ["lot_id"], ["id"])
    op.create_index("ix_zones_lot_id", "zones", ["lot_id"])
    op.add_column(
        "zones",
        sa.Column(
            "outline",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )
    op.add_column(
        "spots", sa.Column("walk_m", sa.Float(), server_default=sa.text("0"), nullable=False)
    )


def downgrade() -> None:
    op.drop_column("spots", "walk_m")
    op.drop_column("zones", "outline")
    op.drop_index("ix_zones_lot_id", table_name="zones")
    op.drop_constraint("zones_lot_id_fkey", "zones", type_="foreignkey")
    op.drop_column("zones", "lot_id")
    op.alter_column("zones", "code", type_=sa.String(length=1), existing_nullable=False)
    op.drop_table("campus_features")
    op.execute("DROP TYPE campus_feature_kind")
    op.drop_table("lots")
