"""create media_assets table and add optional media_asset_id links

Revision ID: t9j7603m4k2g
Revises: s8i6592l3j1f
Create Date: 2026-11-25

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "t9j7603m4k2g"
down_revision: Union[str, None] = "s8i6592l3j1f"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_context().as_sql:
        tables: list[str] = []
        insp = None
    else:
        conn = op.get_bind()
        insp = sa.inspect(conn)
        tables = insp.get_table_names()

    if "media_assets" not in tables:
        op.create_table(
            "media_assets",
            sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
            sa.Column(
                "user_id",
                postgresql.UUID(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("bucket_name", sa.String(length=128), nullable=False),
            sa.Column("object_key", sa.String(length=512), nullable=False),
            sa.Column("asset_type", sa.String(length=32), nullable=False),
            sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=True),
            sa.Column("upload_id", sa.String(length=128), nullable=True),
            sa.Column("mime_type", sa.String(length=64), nullable=False),
            sa.Column("file_size", sa.Integer(), nullable=False),
            sa.Column("original_size", sa.Integer(), nullable=True),
            sa.Column("width", sa.Integer(), nullable=True),
            sa.Column("height", sa.Integer(), nullable=True),
            sa.Column("checksum", sa.String(length=64), nullable=True),
            sa.Column("compression_ratio", sa.Float(), nullable=True),
            sa.Column("optimization_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True, server_default="{}"),
            sa.Column("status", sa.String(length=32), nullable=False, server_default="ready"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
            sa.UniqueConstraint("user_id", "upload_id", name="uq_media_assets_user_upload_id"),
        )
        op.create_index("ix_media_assets_user_id", "media_assets", ["user_id"])
        op.create_index("ix_media_assets_object_key", "media_assets", ["object_key"], unique=True)
        op.create_index("ix_media_assets_asset_type", "media_assets", ["asset_type"])
        op.create_index("ix_media_assets_entity_id", "media_assets", ["entity_id"])
        op.create_index("ix_media_assets_upload_id", "media_assets", ["upload_id"])
        op.create_index("ix_media_assets_checksum", "media_assets", ["checksum"])
        op.create_index("ix_media_assets_status", "media_assets", ["status"])
        op.create_index("idx_media_assets_user_type_status", "media_assets", ["user_id", "asset_type", "status"])
        op.create_index("idx_media_assets_entity", "media_assets", ["asset_type", "entity_id"])

    if op.get_context().as_sql or "clothing" in tables:
        clothing_cols = [] if op.get_context().as_sql else [c["name"] for c in insp.get_columns("clothing")]
        if "media_asset_id" not in clothing_cols:
            op.add_column(
                "clothing",
                sa.Column(
                    "media_asset_id",
                    postgresql.UUID(as_uuid=True),
                    sa.ForeignKey("media_assets.id", ondelete="SET NULL"),
                    nullable=True,
                ),
            )
            op.create_index("ix_clothing_media_asset_id", "clothing", ["media_asset_id"])

    if op.get_context().as_sql or "posts" in tables:
        post_cols = [] if op.get_context().as_sql else [c["name"] for c in insp.get_columns("posts")]
        if "media_asset_id" not in post_cols:
            op.add_column(
                "posts",
                sa.Column(
                    "media_asset_id",
                    postgresql.UUID(as_uuid=True),
                    sa.ForeignKey("media_assets.id", ondelete="SET NULL"),
                    nullable=True,
                ),
            )
            op.create_index("ix_posts_media_asset_id", "posts", ["media_asset_id"])

    if op.get_context().as_sql or "users" in tables:
        user_cols = [] if op.get_context().as_sql else [c["name"] for c in insp.get_columns("users")]
        if "avatar_media_id" not in user_cols:
            op.add_column(
                "users",
                sa.Column(
                    "avatar_media_id",
                    postgresql.UUID(as_uuid=True),
                    sa.ForeignKey("media_assets.id", ondelete="SET NULL"),
                    nullable=True,
                ),
            )
            op.create_index("ix_users_avatar_media_id", "users", ["avatar_media_id"])


def downgrade() -> None:
    if op.get_context().as_sql:
        tables = ["users", "posts", "clothing", "media_assets"]
        insp = None
    else:
        conn = op.get_bind()
        insp = sa.inspect(conn)
        tables = insp.get_table_names()

    if "users" in tables:
        user_cols = ["avatar_media_id"] if op.get_context().as_sql else [c["name"] for c in insp.get_columns("users")]
        if "avatar_media_id" in user_cols:
            op.drop_index("ix_users_avatar_media_id", table_name="users")
            op.drop_column("users", "avatar_media_id")

    if "posts" in tables:
        post_cols = ["media_asset_id"] if op.get_context().as_sql else [c["name"] for c in insp.get_columns("posts")]
        if "media_asset_id" in post_cols:
            op.drop_index("ix_posts_media_asset_id", table_name="posts")
            op.drop_column("posts", "media_asset_id")

    if "clothing" in tables:
        clothing_cols = ["media_asset_id"] if op.get_context().as_sql else [c["name"] for c in insp.get_columns("clothing")]
        if "media_asset_id" in clothing_cols:
            op.drop_index("ix_clothing_media_asset_id", table_name="clothing")
            op.drop_column("clothing", "media_asset_id")

    if "media_assets" in tables:
        op.drop_table("media_assets")
