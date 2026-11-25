import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Text, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship
from app.core.database import Base


class Post(Base):
    __tablename__ = "posts"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    caption = Column(Text, nullable=True)
    image_url = Column(Text, nullable=True)
    media_asset_id = Column(UUID(as_uuid=True), ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True, index=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (
        Index("idx_posts_user_created", "user_id", "created_at"),
        Index("idx_posts_created_at", "created_at"),
    )

    # API compatibility properties
    @property
    def location(self):
        return None

    @property
    def occasion(self):
        return "Casual Daily"

    @property
    def tags(self):
        return []

    @property
    def tagged_item_ids(self):
        return []

    @property
    def likes_count(self) -> int:
        return len(self.likes) if self.likes else 0

    @property
    def comments_count(self) -> int:
        return len(self.comments) if self.comments else 0

    @property
    def saves_count(self) -> int:
        return len(self.saved_by) if hasattr(self, "saved_by") and self.saved_by else 0

    # Relationships
    user = relationship("User", back_populates="posts")
    media_asset = relationship("MediaAsset", foreign_keys=[media_asset_id])
    comments = relationship("Comment", back_populates="post", cascade="all, delete-orphan")
    likes = relationship("Like", back_populates="post", cascade="all, delete-orphan")
    saved_by = relationship("SavedItem", back_populates="post", cascade="all, delete-orphan")
    poll = relationship("Poll", back_populates="post", uselist=False, cascade="all, delete-orphan", passive_deletes=True)
