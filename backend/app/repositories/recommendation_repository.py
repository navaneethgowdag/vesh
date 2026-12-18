from datetime import datetime, date, timezone, timedelta
from typing import Optional, List, Dict, Any
from uuid import UUID
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import cast, Date
from app.models.recommendation import Recommendation
from app.models.recommendation_feedback import RecommendationFeedback, encode_feedback_reason
from app.models.wear_history import WearHistory
from app.models.outfit import Outfit, outfit_clothing
from app.models.clothing import Clothing


class RecommendationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, rec_id: UUID) -> Optional[Recommendation]:
        return (
            self.db.query(Recommendation)
            .options(joinedload(Recommendation.outfit).joinedload(Outfit.clothing_items))
            .filter(Recommendation.id == rec_id)
            .first()
        )

    def create(
        self,
        user_id: UUID,
        outfit_id: Optional[UUID] = None,
        recommendation_score: Optional[float] = 0.9,
        temperature: Optional[float] = None,
        feels_like_temperature: Optional[float] = None,
        humidity: Optional[float] = None,
        weather_condition: Optional[str] = None,
        rain_probability: Optional[float] = None,
        occasion: Optional[str] = None,
        season: Optional[str] = None,
        model_version: str = "deterministic-v1",
        target_date: Optional[date] = None,
        shown_to_user: bool = True,
        viewed_at: Optional[datetime] = None,
        outfit_fingerprint: Optional[str] = None,
        item_ids: Optional[List[str]] = None,
        db_status: Optional[str] = None,
        status_val: str = "active",
        commit: bool = True,
        **extra,
    ) -> Recommendation:
        now = datetime.now(timezone.utc)
        resolved_status = db_status or status_val or "active"
        rec = Recommendation(
            user_id=user_id,
            outfit_id=outfit_id,
            recommendation_score=recommendation_score,
            temperature=temperature,
            feels_like_temperature=feels_like_temperature,
            humidity=humidity,
            weather_condition=weather_condition,
            rain_probability=rain_probability,
            occasion=occasion,
            season=season,
            model_version=model_version,
            target_date=target_date,
            shown_to_user=bool(shown_to_user),
            viewed_at=viewed_at if viewed_at is not None else (now if shown_to_user else None),
            outfit_fingerprint=outfit_fingerprint,
            item_ids=item_ids,
            db_status=resolved_status,
        )
        rec._status = resolved_status
        self.db.add(rec)
        if commit:
            prev_expire = getattr(self.db, "expire_on_commit", True)
            try:
                self.db.expire_on_commit = False
                self.db.commit()
                self.db.refresh(rec)
            finally:
                self.db.expire_on_commit = prev_expire
        else:
            self.db.flush()
        return rec

    def get_recent_history_window(
        self,
        user_id: UUID,
        window_days: int = 7,
        reference_date: Optional[date] = None,
        limit: int = 100,
    ) -> List[Recommendation]:
        """
        Efficiently retrieves recent recommendations within the N-day window
        alongside their outfit items and feedback in bounded eager-loaded queries.
        """
        ref = reference_date or date.today()
        cutoff_dt = datetime.combine(ref - timedelta(days=max(1, window_days)), datetime.min.time(), tzinfo=timezone.utc)
        return (
            self.db.query(Recommendation)
            .options(
                joinedload(Recommendation.outfit).joinedload(Outfit.clothing_items),
                joinedload(Recommendation.feedback),
            )
            .filter(
                Recommendation.user_id == user_id,
                Recommendation.created_at >= cutoff_dt,
            )
            .order_by(Recommendation.created_at.desc())
            .limit(limit)
            .all()
        )

    def mark_shown(self, recommendation_id: UUID, user_id: UUID) -> None:
        """Marks a recommendation as actually shown to the user without expiring session objects."""
        now = datetime.now(timezone.utc)
        prev_expire = getattr(self.db, "expire_on_commit", True)
        try:
            self.db.expire_on_commit = False
            rec = (
                self.db.query(Recommendation)
                .filter(Recommendation.id == recommendation_id, Recommendation.user_id == user_id)
                .first()
            )
            if rec and not getattr(rec, "shown_to_user", False):
                rec.shown_to_user = True
                if not rec.viewed_at:
                    rec.viewed_at = now
                self.db.commit()
        except Exception:
            self.db.rollback()
        finally:
            self.db.expire_on_commit = prev_expire

    def list_history(self, user_id: UUID, limit: int = 30) -> List[Recommendation]:
        return (
            self.db.query(Recommendation)
            .options(joinedload(Recommendation.outfit).joinedload(Outfit.clothing_items))
            .filter(Recommendation.user_id == user_id)
            .order_by(Recommendation.created_at.desc())
            .limit(limit)
            .all()
        )

    def save_feedback(
        self,
        user_id: UUID,
        recommendation_id: UUID,
        action: str,
        reason: Optional[str] = None,
        feedback_value: Optional[float] = None,
        **extra,
    ) -> Optional[RecommendationFeedback]:
        try:
            mapped_action = action.lower()
            if mapped_action in ("accept", "scheduled"):
                mapped_action = "save"
            elif mapped_action in ("dismiss", "rejected"):
                mapped_action = "reject"

            # Compute feedback_value from reason if provided
            if reason and feedback_value is None:
                feedback_value = encode_feedback_reason(reason)

            # Deduplication: check if same feedback was submitted within recent 5 minutes
            five_mins_ago = datetime.now(timezone.utc) - timedelta(minutes=5)
            existing = (
                self.db.query(RecommendationFeedback)
                .filter(
                    RecommendationFeedback.user_id == user_id,
                    RecommendationFeedback.recommendation_id == recommendation_id,
                    RecommendationFeedback.action == mapped_action,
                    RecommendationFeedback.created_at >= five_mins_ago,
                )
                .first()
            )
            if existing:
                if reason and not existing.feedback_value:
                    existing.feedback_value = feedback_value
                    self.db.commit()
                    self.db.refresh(existing)
                return existing

            feedback = RecommendationFeedback(
                user_id=user_id,
                recommendation_id=recommendation_id,
                action=mapped_action,
                feedback_value=feedback_value,
            )
            self.db.add(feedback)

            # If action is wear or view, update recommendation visibility / wear tracking
            rec = self.get_by_id(recommendation_id)
            if rec and mapped_action == "view" and not rec.shown_to_user:
                rec.shown_to_user = True
                rec.viewed_at = datetime.now(timezone.utc)
            if rec and rec.outfit_id and mapped_action == "wear":
                self.record_wear(
                    user_id=user_id,
                    outfit_id=rec.outfit_id,
                    temperature=rec.temperature,
                    feels_like_temperature=rec.feels_like_temperature,
                    humidity=rec.humidity,
                    weather_condition=rec.weather_condition,
                    rain_probability=rec.rain_probability,
                    occasion=rec.occasion,
                    season=rec.season,
                )

            self.db.commit()
            self.db.refresh(feedback)
            return feedback
        except Exception:
            self.db.rollback()
            return None

    def record_wear(
        self,
        user_id: UUID,
        outfit_id: UUID,
        temperature: Optional[float] = None,
        feels_like_temperature: Optional[float] = None,
        humidity: Optional[float] = None,
        weather_condition: Optional[str] = None,
        rain_probability: Optional[float] = None,
        occasion: Optional[str] = None,
        season: Optional[str] = None,
        user_rating: Optional[int] = None,
        increment_wear_count: bool = True,
        worn_on: Optional[date] = None,
    ) -> Optional[WearHistory]:
        """
        Records an outfit wear event in Neon PostgreSQL.
        Prevents duplicate wear events submitted on the same calendar date.
        Optionally increments wear_count on individual clothing pieces when caller isn't also delegating to LaundryService.
        """
        try:
            today_date = worn_on or date.today()
            # Serialize concurrent submissions for the same owned outfit.
            self.db.query(Outfit.id).filter(Outfit.id == outfit_id, Outfit.user_id == user_id).with_for_update().one()
            day_start = datetime(today_date.year, today_date.month, today_date.day, tzinfo=timezone.utc)
            day_end = day_start + timedelta(days=1)
            # Idempotency check: duplicate wear on same day
            existing_today = (
                self.db.query(WearHistory)
                .filter(
                    WearHistory.user_id == user_id,
                    WearHistory.outfit_id == outfit_id,
                    WearHistory.worn_at >= day_start,
                    WearHistory.worn_at < day_end,
                )
                .first()
            )
            if existing_today:
                existing_today._is_new = False
                return existing_today

            wear_entry = WearHistory(
                user_id=user_id,
                outfit_id=outfit_id,
                worn_at=datetime.combine(today_date, datetime.now(timezone.utc).timetz()),
                temperature=temperature,
                feels_like_temperature=feels_like_temperature,
                humidity=humidity,
                weather_condition=weather_condition,
                rain_probability=rain_probability,
                occasion=occasion,
                season=season,
                user_rating=user_rating,
            )
            self.db.add(wear_entry)

            # Increment wear_count on each individual clothing item unless caller delegates that to LaundryService
            if increment_wear_count:
                outfit = self.db.query(Outfit).filter(Outfit.id == outfit_id).first()
                if outfit and outfit.clothing_items:
                    for item in outfit.clothing_items:
                        item.wear_count = (item.wear_count or 0) + 1
                        item.updated_at = datetime.now(timezone.utc)

            self.db.commit()
            self.db.refresh(wear_entry)
            wear_entry._is_new = True
            return wear_entry
        except Exception:
            self.db.rollback()
            return None

    def undo_wear(
        self,
        user_id: UUID,
        outfit_id: UUID,
        worn_on: Optional[date] = None,
    ) -> bool:
        """Removes a WearHistory record for the given outfit and calendar date if present."""
        try:
            target_day = worn_on or date.today()
            day_start = datetime(target_day.year, target_day.month, target_day.day, tzinfo=timezone.utc)
            day_end = day_start + timedelta(days=1)
            entries = (
                self.db.query(WearHistory)
                .filter(
                    WearHistory.user_id == user_id,
                    WearHistory.outfit_id == outfit_id,
                    WearHistory.worn_at >= day_start,
                    WearHistory.worn_at < day_end,
                )
                .all()
            )
            if not entries:
                # Also match latest local-date record on today/target_day across timezone offsets
                candidates = (
                    self.db.query(WearHistory)
                    .filter(WearHistory.user_id == user_id, WearHistory.outfit_id == outfit_id)
                    .order_by(WearHistory.worn_at.desc())
                    .limit(10)
                    .all()
                )
                entries = [c for c in candidates if c.worn_at and c.worn_at.date() == target_day]
            if not entries:
                return False
            for existing in entries:
                self.db.delete(existing)
            self.db.commit()
            return True
        except Exception:
            self.db.rollback()
            return False

    def get_feedback_for_user(self, user_id: UUID, limit: int = 100) -> List[RecommendationFeedback]:
        return (
            self.db.query(RecommendationFeedback)
            .filter(RecommendationFeedback.user_id == user_id)
            .order_by(RecommendationFeedback.created_at.desc())
            .limit(limit)
            .all()
        )

    def get_wear_history(self, user_id: UUID, limit: int = 50) -> List[WearHistory]:
        return (
            self.db.query(WearHistory)
            .filter(WearHistory.user_id == user_id)
            .order_by(WearHistory.worn_at.desc())
            .limit(limit)
            .all()
        )
