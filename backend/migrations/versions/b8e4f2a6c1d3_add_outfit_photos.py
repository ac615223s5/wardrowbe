"""add outfit photos

Revision ID: b8e4f2a6c1d3
Revises: a7d3c9e1f5b2
Create Date: 2026-11-22

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "b8e4f2a6c1d3"
down_revision: str | None = "a7d3c9e1f5b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "outfit_photos",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "outfit_id",
            UUID(as_uuid=True),
            sa.ForeignKey("outfits.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("image_path", sa.String(500), nullable=False),
        sa.Column("thumbnail_path", sa.String(500), nullable=True),
        sa.Column("medium_path", sa.String(500), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_outfit_photos_outfit_id", "outfit_photos", ["outfit_id"])


def downgrade() -> None:
    op.drop_index("ix_outfit_photos_outfit_id", table_name="outfit_photos")
    op.drop_table("outfit_photos")
