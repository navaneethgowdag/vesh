"""Drop social interaction tables and users.bio column

Revision ID: x3n1047q8o6k
Revises: w2m0936p7n5j
Create Date: 2026-12-16 18:15:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "x3n1047q8o6k"
down_revision: Union[str, None] = "w2m0936p7n5j"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _uuid_type():
    return sa.String(length=36).with_variant(postgresql.UUID(as_uuid=True), "postgresql")


def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


SOCIAL_INDEXES = [
    "idx_posts_user_created",
    "idx_posts_created_at",
    "ix_posts_media_asset_id",
    "idx_follows_following_id",
    "idx_comments_post_created",
    "idx_comments_user_id",
    "idx_likes_post_id",
    "idx_notifications_user_created",
    "idx_notifications_user_unread",
    "idx_saved_post_id",
    "idx_collections_user_created",
]

# Child-first dependency order
SOCIAL_TABLES_DROP_ORDER = [
    "community_posts",
    "community_members",
    "poll_votes",
    "poll_options",
    "polls",
    "messages",
    "conversation_participants",
    "conversations",
    "user_blocks",
    "comments",
    "likes",
    "saved",
    "follows",
    "collections",
    "notifications",
    "communities",
    "posts",
]


def upgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)

    for idx_name in SOCIAL_INDEXES:
        op.execute(f"DROP INDEX IF EXISTS {idx_name}")

    for table_name in SOCIAL_TABLES_DROP_ORDER:
        op.execute(f"DROP TABLE IF EXISTS {table_name}")

    user_cols = {c["name"] for c in insp.get_columns("users")}
    if "bio" in user_cols:
        op.drop_column("users", "bio")


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    existing_tables = set(insp.get_table_names())

    user_cols = {c["name"] for c in insp.get_columns("users")}
    if "bio" not in user_cols:
        op.add_column("users", sa.Column("bio", sa.Text(), nullable=True))

    if "posts" not in existing_tables:
        op.create_table(
            "posts",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("user_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("outfit_id", _uuid_type(), sa.ForeignKey("outfits.id", ondelete="SET NULL"), nullable=True, index=True),
            sa.Column("caption", sa.Text(), nullable=True),
            sa.Column("image_url", sa.Text(), nullable=True),
            sa.Column("media_asset_id", _uuid_type(), sa.ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True, index=True),
            sa.Column("tags", _json_type(), nullable=True),
            sa.Column("likes_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("comments_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("is_featured", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "communities" not in existing_tables:
        op.create_table(
            "communities",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("slug", sa.String(length=140), nullable=False, unique=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("category", sa.String(length=60), nullable=True),
            sa.Column("cover_image_url", sa.Text(), nullable=True),
            sa.Column("creator_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("member_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("is_private", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "notifications" not in existing_tables:
        op.create_table(
            "notifications",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("user_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("actor_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("type", sa.String(length=50), nullable=False),
            sa.Column("post_id", _uuid_type(), sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=True),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "collections" not in existing_tables:
        op.create_table(
            "collections",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("user_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("name", sa.String(length=100), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("is_private", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "follows" not in existing_tables:
        op.create_table(
            "follows",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("follower_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("following_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("follower_id", "following_id", name="uq_follow"),
        )

    if "saved" not in existing_tables:
        op.create_table(
            "saved",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("user_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("post_id", _uuid_type(), sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("collection_id", _uuid_type(), sa.ForeignKey("collections.id", ondelete="SET NULL"), nullable=True, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("user_id", "post_id", name="uq_saved_user_post"),
        )

    if "likes" not in existing_tables:
        op.create_table(
            "likes",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("user_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("post_id", _uuid_type(), sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("user_id", "post_id", name="uq_like_user_post"),
        )

    if "comments" not in existing_tables:
        op.create_table(
            "comments",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("post_id", _uuid_type(), sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("user_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("text", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "user_blocks" not in existing_tables:
        op.create_table(
            "user_blocks",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("blocker_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("blocked_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("blocker_id", "blocked_id", name="uq_user_block"),
        )

    if "conversations" not in existing_tables:
        op.create_table(
            "conversations",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "conversation_participants" not in existing_tables:
        op.create_table(
            "conversation_participants",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("conversation_id", _uuid_type(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("user_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("last_read_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("conversation_id", "user_id", name="uq_conversation_participant"),
        )

    if "messages" not in existing_tables:
        op.create_table(
            "messages",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("conversation_id", _uuid_type(), sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("sender_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("body", sa.Text(), nullable=True),
            sa.Column("shared_post_id", _uuid_type(), sa.ForeignKey("posts.id", ondelete="SET NULL"), nullable=True),
            sa.Column("shared_outfit_id", _uuid_type(), sa.ForeignKey("outfits.id", ondelete="SET NULL"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "polls" not in existing_tables:
        op.create_table(
            "polls",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("user_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("question", sa.Text(), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("is_closed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "poll_options" not in existing_tables:
        op.create_table(
            "poll_options",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("poll_id", _uuid_type(), sa.ForeignKey("polls.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("label", sa.String(length=120), nullable=False),
            sa.Column("image_url", sa.Text(), nullable=True),
            sa.Column("outfit_id", _uuid_type(), sa.ForeignKey("outfits.id", ondelete="SET NULL"), nullable=True),
            sa.Column("vote_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        )

    if "poll_votes" not in existing_tables:
        op.create_table(
            "poll_votes",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("poll_id", _uuid_type(), sa.ForeignKey("polls.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("option_id", _uuid_type(), sa.ForeignKey("poll_options.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("user_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("poll_id", "user_id", name="uq_poll_vote_user"),
        )

    if "community_members" not in existing_tables:
        op.create_table(
            "community_members",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("community_id", _uuid_type(), sa.ForeignKey("communities.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("user_id", _uuid_type(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("role", sa.String(length=30), nullable=False, server_default="member"),
            sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("community_id", "user_id", name="uq_community_member"),
        )

    if "community_posts" not in existing_tables:
        op.create_table(
            "community_posts",
            sa.Column("id", _uuid_type(), primary_key=True),
            sa.Column("community_id", _uuid_type(), sa.ForeignKey("communities.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("post_id", _uuid_type(), sa.ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("community_id", "post_id", name="uq_community_post"),
        )
