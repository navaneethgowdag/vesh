"""
Dedicated Daily Cloth Suggestion Cache Model (`daily_cloth_suggestions`).

Stores complete daily outfit & enrichment snapshots keyed by
`(user_id, suggestion_date, occasion)` alongside a deterministic
`wardrobe_fingerprint` so subsequent page loads fetch directly from the
database without re-running ML ranking, weather, or gap analysis unless
clothing items are updated or explicit regeneration is requested.
"""

import uuid
from datetime import datetime, date, timezone
from sqlalchemy import Column, String, Date, DateTime, ForeignKey, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship

from app.core.database import Base


class DailyClothSuggestion(Base):
    __tablename__ = "daily_cloth_suggestions"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    suggestion_date = Column(Date, nullable=False, index=True)
    occasion = Column(String(100), nullable=False, default="Everyday")
    calendar_event_id = Column(UUID(as_uuid=True), nullable=True)

    wardrobe_fingerprint = Column(String(64), nullable=False)
    weather_city = Column(String(120), nullable=True)
    status = Column(String(50), nullable=False, default="active")  # active | stale | worn | no_items | partial_outfit

    outfit_id = Column(UUID(as_uuid=True), nullable=True)
    recommendation_id = Column(UUID(as_uuid=True), nullable=True)
    item_ids = Column(JSONB, default=list, nullable=False)
    full_payload = Column(JSONB, default=dict, nullable=False)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user = relationship("User")

    __table_args__ = (
        UniqueConstraint("user_id", "suggestion_date", "occasion", name="uq_daily_cloth_sug_user_date_occ"),
        Index("ix_daily_cloth_sug_user_date", "user_id", "suggestion_date"),
    )

    def __init__(self, **kwargs):
        now = datetime.now(timezone.utc)
        kwargs.setdefault("id", uuid.uuid4())
        kwargs.setdefault("created_at", now)
        kwargs.setdefault("updated_at", now)
        kwargs.setdefault("item_ids", [])
        kwargs.setdefault("full_payload", {})
        super().__init__(**kwargs)
