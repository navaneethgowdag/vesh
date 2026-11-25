"""
MediaAsset model (`media_assets` table) — Neon PostgreSQL source of truth for
Backblaze B2 object keys, dimensions, MIME type, SHA-256 checksum, compression
diagnostics, idempotent upload tokens, and lifecycle status.

Never stores raw image binaries or permanent signed URLs.
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
    JSON,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id = Column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bucket_name = Column(String(128), nullable=False)
    object_key = Column(String(512), unique=True, nullable=False, index=True)
    asset_type = Column(String(32), nullable=False, index=True)  # wardrobe | profile | post | moment | media
    entity_id = Column(Uuid(as_uuid=True), nullable=True, index=True)
    upload_id = Column(String(128), nullable=True, index=True)
    mime_type = Column(String(64), nullable=False)
    file_size = Column(Integer, nullable=False)
    original_size = Column(Integer, nullable=True)
    width = Column(Integer, nullable=True)
    height = Column(Integer, nullable=True)
    checksum = Column(String(64), nullable=True, index=True)
    compression_ratio = Column(Float, nullable=True)
    optimization_metadata = Column(JSON().with_variant(JSONB(), "postgresql"), nullable=True, default=dict)
    status = Column(String(32), nullable=False, default="ready", index=True)  # pending | ready | failed | deleted

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    user = relationship("User", foreign_keys=[user_id])

    __table_args__ = (
        UniqueConstraint("user_id", "upload_id", name="uq_media_assets_user_upload_id"),
        Index("idx_media_assets_user_type_status", "user_id", "asset_type", "status"),
        Index("idx_media_assets_entity", "asset_type", "entity_id"),
    )
