"""Ensure outfits created_at/updated_at have DB defaults and backfill any null rows.

Revision ID: u0k8714n5l3h
Revises: t9j7603m4k2g
Create Date: 2026-11-26 21:35:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "u0k8714n5l3h"
down_revision: Union[str, None] = "t9j7603m4k2g"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "outfits" not in insp.get_table_names():
        return

    # Safely backfill any legacy null timestamps using surviving sibling timestamp or NOW()
    op.execute(
        sa.text(
            "UPDATE outfits "
            "SET created_at = COALESCE(created_at, updated_at, CURRENT_TIMESTAMP), "
            "    updated_at = COALESCE(updated_at, created_at, CURRENT_TIMESTAMP) "
            "WHERE created_at IS NULL OR updated_at IS NULL"
        )
    )

    if bind.dialect.name == "postgresql":
        op.alter_column(
            "outfits",
            "created_at",
            existing_type=sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        )
        op.alter_column(
            "outfits",
            "updated_at",
            existing_type=sa.DateTime(timezone=True),
            server_default=sa.text("NOW()"),
            nullable=False,
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "outfits" not in insp.get_table_names():
        return

    if bind.dialect.name == "postgresql":
        op.alter_column(
            "outfits",
            "created_at",
            existing_type=sa.DateTime(timezone=True),
            server_default=None,
            nullable=False,
        )
        op.alter_column(
            "outfits",
            "updated_at",
            existing_type=sa.DateTime(timezone=True),
            server_default=None,
            nullable=False,
        )
