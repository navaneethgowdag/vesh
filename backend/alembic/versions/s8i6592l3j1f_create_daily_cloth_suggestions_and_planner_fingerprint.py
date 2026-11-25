"""create daily_cloth_suggestions table and planner fingerprint columns

Revision ID: s8i6592l3j1f
Revises: r7h5481k2i0e
Create Date: 2026-11-25

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "s8i6592l3j1f"
down_revision: Union[str, None] = "r7h5481k2i0e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    tables = insp.get_table_names()

    if "daily_cloth_suggestions" not in tables:
        op.create_table(
            "daily_cloth_suggestions",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("suggestion_date", sa.Date(), nullable=False),
            sa.Column("occasion", sa.String(length=100), nullable=False, server_default="Everyday"),
            sa.Column("calendar_event_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("wardrobe_fingerprint", sa.String(length=64), nullable=False),
            sa.Column("weather_city", sa.String(length=120), nullable=True),
            sa.Column("status", sa.String(length=50), nullable=False, server_default="active"),
            sa.Column("outfit_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("recommendation_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("item_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
            sa.Column("full_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        )
        op.create_unique_constraint("uq_daily_cloth_sug_user_date_occ", "daily_cloth_suggestions", ["user_id", "suggestion_date", "occasion"])
        op.create_index("ix_daily_cloth_sug_user_date", "daily_cloth_suggestions", ["user_id", "suggestion_date"])

    if "weekly_plans" in tables:
        wp_cols = [c["name"] for c in insp.get_columns("weekly_plans")]
        if "wardrobe_fingerprint" not in wp_cols:
            op.add_column("weekly_plans", sa.Column("wardrobe_fingerprint", sa.String(length=64), nullable=True))
        if "weather_city" not in wp_cols:
            op.add_column("weekly_plans", sa.Column("weather_city", sa.String(length=120), nullable=True))


def downgrade() -> None:
    conn = op.get_bind()
    insp = sa.inspect(conn)
    tables = insp.get_table_names()

    if "daily_cloth_suggestions" in tables:
        op.drop_table("daily_cloth_suggestions")
    if "weekly_plans" in tables:
        wp_cols = [c["name"] for c in insp.get_columns("weekly_plans")]
        if "weather_city" in wp_cols:
            op.drop_column("weekly_plans", "weather_city")
        if "wardrobe_fingerprint" in wp_cols:
            op.drop_column("weekly_plans", "wardrobe_fingerprint")
