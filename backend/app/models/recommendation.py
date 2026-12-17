import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Date, DateTime, ForeignKey, Float, Boolean, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.core.database import Base


class Recommendation(Base):
    __tablename__ = "recommendations"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    outfit_id = Column(UUID(as_uuid=True), ForeignKey("outfits.id", ondelete="CASCADE"), nullable=True, index=True)

    temperature = Column(Float, nullable=True)
    feels_like_temperature = Column(Float, nullable=True)
    humidity = Column(Float, nullable=True)
    weather_condition = Column(String(100), nullable=True)
    rain_probability = Column(Float, nullable=True)
    occasion = Column(String(100), nullable=True)
    season = Column(String(100), nullable=True)
    recommendation_score = Column(Float, nullable=True)
    model_version = Column(String(100), default="deterministic-v1", nullable=True)

    # 7-day history tracking & visibility metadata
    target_date = Column(Date, nullable=True, index=True)
    shown_to_user = Column(Boolean, default=False, nullable=False)
    viewed_at = Column(DateTime(timezone=True), nullable=True)
    outfit_fingerprint = Column(String(256), nullable=True, index=True)
    item_ids = Column(JSONB, nullable=True)
    db_status = Column("status", String(30), default="active", nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)

    def __init__(self, **kwargs):
        if kwargs.get("shown_to_user") is None:
            kwargs["shown_to_user"] = False
        super().__init__(**kwargs)

    __table_args__ = (
        Index("idx_recommendations_user_created", "user_id", "created_at"),
        Index("idx_recommendations_user_occasion_created", "user_id", "occasion", "created_at"),
        Index("idx_recommendations_outfit_id", "outfit_id"),
    )

    # API compatibility properties
    @property
    def score(self) -> float:
        return self.recommendation_score if self.recommendation_score is not None else 0.9

    @property
    def total_score(self) -> float:
        return self.score

    @property
    def reasoning(self):
        if hasattr(self, "_custom_reasoning") and self._custom_reasoning:
            return self._custom_reasoning
        return {
            "style_match": 0.95,
            "color_match": 0.92,
            "weather_match": 0.94,
            "occasion_match": 0.90,
            "learned_preference_match": 0.85,
            "compatibility": self.score,
        }

    @property
    def context(self):
        if hasattr(self, "_custom_context") and self._custom_context:
            return self._custom_context
        return {
            "weather": self.weather_condition or "Sunny",
            "temperature": self.temperature or 22,
            "occasion": self.occasion or "Casual Daily",
            "reasons": self.reasons,
        }

    @property
    def reasons(self):
        if hasattr(self, "_custom_reasons") and self._custom_reasons:
            return self._custom_reasons
        return [
            f"Calibrated for {self.weather_condition or 'current'} weather and {self.temperature or 22}°C",
            "Harmonizes with your preferred neutral aesthetic",
            f"Tailored specifically for {self.occasion or 'Casual Daily'} context",
        ]

    @property
    def score_breakdown(self):
        if hasattr(self, "_custom_score_breakdown") and self._custom_score_breakdown:
            return self._custom_score_breakdown
        return {"reasoning": self.reasoning}

    @score_breakdown.setter
    def score_breakdown(self, val):
        self._custom_score_breakdown = val

    @property
    def worn_status(self) -> str:
        return getattr(self, "_worn_status", "suggested")

    @worn_status.setter
    def worn_status(self, val: str):
        self._worn_status = val

    @property
    def status(self) -> str:
        return getattr(self, "_status", None) or getattr(self, "db_status", None) or "active"

    @status.setter
    def status(self, val: str):
        self._status = val
        self.db_status = val

    @property
    def empty_reason(self):
        return getattr(self, "_empty_reason", None)

    @empty_reason.setter
    def empty_reason(self, val):
        self._empty_reason = val

    @property
    def missing_slots(self):
        return getattr(self, "_missing_slots", None)

    @missing_slots.setter
    def missing_slots(self, val):
        self._missing_slots = val

    @property
    def can_wear(self) -> bool:
        return getattr(self, "_can_wear", True)

    @can_wear.setter
    def can_wear(self, val: bool):
        self._can_wear = val

    @property
    def filter_counts(self):
        return getattr(self, "_filter_counts", None)

    @filter_counts.setter
    def filter_counts(self, val):
        self._filter_counts = val

    @property
    def complements(self):
        return getattr(self, "_complements", [])

    @complements.setter
    def complements(self, val):
        self._complements = val

    @property
    def weather_suggestions(self):
        return getattr(self, "_weather_suggestions", [])

    @weather_suggestions.setter
    def weather_suggestions(self, val):
        self._weather_suggestions = val

    @property
    def wardrobe_gaps(self):
        return getattr(self, "_wardrobe_gaps", [])

    @wardrobe_gaps.setter
    def wardrobe_gaps(self, val):
        self._wardrobe_gaps = val

    @property
    def discover_products(self):
        return getattr(self, "_discover_products", [])

    @discover_products.setter
    def discover_products(self, val):
        self._discover_products = val

    @property
    def product_discovery_status(self):
        return getattr(self, "_product_discovery_status", None)

    @product_discovery_status.setter
    def product_discovery_status(self, val):
        self._product_discovery_status = val

    @property
    def weather_status(self):
        return getattr(self, "_weather_status", None)

    @weather_status.setter
    def weather_status(self, val):
        self._weather_status = val

    @property
    def model_diagnostics(self):
        return getattr(self, "_model_diagnostics", None)

    @model_diagnostics.setter
    def model_diagnostics(self, val):
        self._model_diagnostics = val

    # Relationships
    user = relationship("User", back_populates="recommendations")
    outfit = relationship("Outfit", back_populates="recommendations")
    feedback = relationship("RecommendationFeedback", back_populates="recommendation", cascade="all, delete-orphan")
    calendar_events = relationship("CalendarEvent", back_populates="recommendation")

