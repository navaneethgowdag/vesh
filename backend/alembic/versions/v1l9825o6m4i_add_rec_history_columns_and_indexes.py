"""Add 7-day recommendation history columns and composite indexes.

Revision ID: v1l9825o6m4i
Revises: u0k8714n5l3h
Create Date: 2026-11-27 08:25:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "v1l9825o6m4i"
down_revision = "u0k8714n5l3h"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())
    is_pg = bind.dialect.name == "postgresql"

    if "recommendations" in tables:
        cols = {c["name"] for c in insp.get_columns("recommendations")}
        idxs = {i["name"] for i in insp.get_indexes("recommendations")}

        if "target_date" not in cols:
            op.add_column("recommendations", sa.Column("target_date", sa.Date(), nullable=True))
        if "shown_to_user" not in cols:
            op.add_column(
                "recommendations",
                sa.Column("shown_to_user", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            )
        if "viewed_at" not in cols:
            op.add_column("recommendations", sa.Column("viewed_at", sa.DateTime(timezone=True), nullable=True))
        if "outfit_fingerprint" not in cols:
            op.add_column("recommendations", sa.Column("outfit_fingerprint", sa.String(length=256), nullable=True))
        if "item_ids" not in cols:
            json_type = postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()
            op.add_column("recommendations", sa.Column("item_ids", json_type, nullable=True))
        if "status" not in cols:
            op.add_column(
                "recommendations",
                sa.Column("status", sa.String(length=30), nullable=True, server_default="active"),
            )

        if "idx_recommendations_user_created" not in idxs:
            op.create_index("idx_recommendations_user_created", "recommendations", ["user_id", "created_at"])
        if "idx_recommendations_outfit_fingerprint" not in idxs:
            op.create_index("idx_recommendations_outfit_fingerprint", "recommendations", ["outfit_fingerprint"])

    if "recommendation_feedback" in tables:
        fb_idxs = {i["name"] for i in insp.get_indexes("recommendation_feedback")}
        if "idx_rec_feedback_user_created" not in fb_idxs:
            op.create_index("idx_rec_feedback_user_created", "recommendation_feedback", ["user_id", "created_at"])
        if "idx_rec_feedback_user_action_created" not in fb_idxs:
            op.create_index(
                "idx_rec_feedback_user_action_created",
                "recommendation_feedback",
                ["user_id", "action", "created_at"],
            )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    if "recommendation_feedback" in tables:
        fb_idxs = {i["name"] for i in insp.get_indexes("recommendation_feedback")}
        if "idx_rec_feedback_user_action_created" in fb_idxs:
            op.drop_index("idx_rec_feedback_user_action_created", table_name="recommendation_feedback")
        if "idx_rec_feedback_user_created" in fb_idxs:
            op.drop_index("idx_rec_feedback_user_created", table_name="recommendation_feedback")

    if "recommendations" in tables:
        idxs = {i["name"] for i in insp.get_indexes("recommendations")}
        cols = {c["name"] for c in insp.get_columns("recommendations")}
        if "idx_recommendations_outfit_fingerprint" in idxs:
            op.drop_index("idx_recommendations_outfit_fingerprint", table_name="recommendations")
        if "idx_recommendations_user_created" in idxs:
            op.drop_index("idx_recommendations_user_created", table_name="recommendations")
        for col in ("status", "item_ids", "outfit_fingerprint", "viewed_at", "shown_to_user", "target_date"):
            if col in cols:
                op.drop_column("recommendations", col)
