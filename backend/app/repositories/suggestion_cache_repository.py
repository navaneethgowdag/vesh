"""
Dedicated Persistence & Fingerprinting Repository for:
1. Daily Cloth Suggestions (`daily_cloth_suggestions`)
2. Weekly Cloth Planner fingerprint invalidation (`weekly_plans` / fallback store)

Eliminates redundant ML scoring, WardrobeGapService DB scans, and weather/complement
re-computation whenever the user's wardrobe and weekly/daily selections have not changed.
"""

from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional, Set
from uuid import UUID

from sqlalchemy import inspect
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models.clothing import Clothing
from app.models.daily_suggestion import DailyClothSuggestion
from app.models.learned_preference import LearnedPreference
from app.models.user_preference import UserPreference

logger = logging.getLogger("tailorbird.suggestion_cache")

# Process-level table cache to avoid repeating pg_catalog inspect() queries on every request.
_INSPECTED_TABLES: Optional[Set[str]] = None


def get_known_tables(db: Session, refresh: bool = False) -> Set[str]:
    """Inspect physical database tables once per process."""
    global _INSPECTED_TABLES
    if _INSPECTED_TABLES is None or refresh:
        try:
            insp = inspect(db.bind)
            _INSPECTED_TABLES = set(insp.get_table_names())
        except Exception:
            _INSPECTED_TABLES = set()
    return _INSPECTED_TABLES


def compute_wardrobe_fingerprint(db: Session, user_id: UUID) -> str:
    """
    Fast scalar fingerprint of the user's wardrobe items, laundry statuses,
    processing states, and styling preferences. Any garment add/edit/delete,
    laundry change, or preference edit alters this hash automatically.
    """
    hasher = hashlib.sha256(b"profile-routine-v2")
    try:
        rows = (
            db.query(
                Clothing.id,
                Clothing.updated_at,
                Clothing.laundry_status,
                Clothing.processing_status,
                Clothing.review_required,
                Clothing.category,
                Clothing.color,
                Clothing.occasion,
                Clothing.wear_count_since_wash,
            )
            .filter(Clothing.user_id == user_id)
            .order_by(Clothing.id.asc())
            .all()
        )
        hasher.update(f"count={len(rows)};".encode("utf-8"))
        for r in rows:
            upd = r.updated_at.isoformat() if getattr(r, "updated_at", None) else ""
            hasher.update(
                f"{r.id}|{upd}|{r.laundry_status}|{r.processing_status}|{r.review_required}|{r.category}|{r.color}|{r.occasion}|{r.wear_count_since_wash};".encode("utf-8")
            )
    except Exception:
        hasher.update(b"wardrobe_unavailable;")

    try:
        pref = db.query(UserPreference.updated_at).filter(UserPreference.user_id == user_id).first()
        if pref and pref.updated_at:
            hasher.update(f"pref={pref.updated_at.isoformat()};".encode("utf-8"))
    except Exception:
        pass

    return hasher.hexdigest()[:32]


def compute_calendar_fingerprint(db: Session, user_id: UUID, start_date: date, end_date: date) -> str:
    """Lightweight fingerprint of calendar events inside [start_date, end_date]."""
    from app.models.calendar_event import CalendarEvent

    hasher = hashlib.sha256()
    try:
        events = (
            db.query(CalendarEvent.id, CalendarEvent.event_date, CalendarEvent.occasion, CalendarEvent.updated_at)
            .filter(
                CalendarEvent.user_id == user_id,
                CalendarEvent.event_date >= start_date,
                CalendarEvent.event_date <= end_date,
            )
            .order_by(CalendarEvent.event_date.asc(), CalendarEvent.id.asc())
            .all()
        )
        for ev in events:
            upd = ev.updated_at.isoformat() if getattr(ev, "updated_at", None) else ""
            hasher.update(f"{ev.id}|{ev.event_date}|{ev.occasion}|{upd};".encode("utf-8"))
    except Exception:
        hasher.update(b"no_cal;")
    return hasher.hexdigest()[:24]


class SuggestionCacheRepository:
    """
    Dual-backend repository storing full pre-computed Daily Cloth Suggestions
    into `daily_cloth_suggestions` (physical PostgreSQL table when DDL is present,
    or structured JSONB bucket in `learned_preferences` when DDL is restricted).
    """

    def __init__(self, db: Session):
        self.db = db

    def _has_physical_table(self) -> bool:
        return "daily_cloth_suggestions" in get_known_tables(self.db)

    def _get_or_create_pref(self, user_id: UUID) -> LearnedPreference:
        pref = self.db.query(LearnedPreference).filter(LearnedPreference.user_id == user_id).first()
        if not pref:
            pref = LearnedPreference(user_id=user_id)
            self.db.add(pref)
            self.db.commit()
            self.db.refresh(pref)
        return pref

    @staticmethod
    def serialize_recommendation_payload(rec: Any, outfit_items: List[Clothing]) -> Dict[str, Any]:
        """Serialize complete daily suggestion & enrichment state to JSON-safe dict."""
        outfit = getattr(rec, "outfit", None)
        return {
            "recommendation_id": str(getattr(rec, "id", "")),
            "outfit_id": str(outfit.id) if getattr(outfit, "id", None) else None,
            "outfit_name": getattr(outfit, "name", None),
            "outfit_description": getattr(outfit, "description", None),
            "outfit_occasion": getattr(outfit, "occasion", None) or getattr(rec, "occasion", None),
            "outfit_season": getattr(outfit, "season", None) or getattr(rec, "season", "All-Season"),
            "score": float(getattr(rec, "recommendation_score", None) or getattr(rec, "score", 0.9) or 0.9),
            "status": getattr(rec, "status", "active"),
            "is_reused": bool(getattr(rec, "is_reused", False)),
            "reused_reason": getattr(rec, "reused_reason", None),
            "fresh_alternatives_available": bool(getattr(rec, "fresh_alternatives_available", True)),
            "history_window_days": int(getattr(rec, "history_window_days", 7) or 7),
            "shown_to_user": bool(getattr(rec, "shown_to_user", False)),
            "can_wear": bool(getattr(rec, "can_wear", True)),
            "worn_status": getattr(rec, "worn_status", "suggested"),
            "temperature": getattr(rec, "temperature", None),
            "feels_like_temperature": getattr(rec, "feels_like_temperature", None),
            "humidity": getattr(rec, "humidity", None),
            "weather_condition": getattr(rec, "weather_condition", None),
            "rain_probability": getattr(rec, "rain_probability", None),
            "reasoning": getattr(rec, "_custom_reasoning", None) or getattr(rec, "reasoning", {}) or {},
            "context": getattr(rec, "_custom_context", None) or getattr(rec, "context", {}) or {},
            "reasons": getattr(rec, "_custom_reasons", None) or getattr(rec, "reasons", []) or [],
            "empty_reason": getattr(rec, "empty_reason", None),
            "missing_slots": getattr(rec, "missing_slots", None),
            "missing_components": getattr(rec, "missing_components", []) or [],
            "filter_counts": getattr(rec, "filter_counts", None),
            "complements": getattr(rec, "complements", []) or [],
            "weather_suggestions": getattr(rec, "weather_suggestions", []) or [],
            "wardrobe_gaps": getattr(rec, "wardrobe_gaps", []) or [],
            "discover_products": getattr(rec, "discover_products", []) or [],
            "product_discovery_status": getattr(rec, "product_discovery_status", None),
            "weather_status": getattr(rec, "weather_status", None),
            "suggestions_version": 2,
            "item_ids": [str(it.id) for it in (outfit_items or []) if getattr(it, "id", None)],
        }

    def get_daily_suggestion(
        self,
        user_id: UUID,
        suggestion_date: date,
        occasion: str,
        expected_fingerprint: Optional[str] = None,
        calendar_event_id: Optional[UUID] = None,
    ) -> Optional[Dict[str, Any]]:
        occ_norm = (occasion or "Everyday").strip().lower()
        row_data: Optional[Dict[str, Any]] = None

        if self._has_physical_table():
            try:
                rec = (
                    self.db.query(DailyClothSuggestion)
                    .filter(
                        DailyClothSuggestion.user_id == user_id,
                        DailyClothSuggestion.suggestion_date == suggestion_date,
                        DailyClothSuggestion.occasion.ilike(occ_norm),
                    )
                    .first()
                )
                if rec:
                    row_data = {
                        "id": str(rec.id),
                        "wardrobe_fingerprint": rec.wardrobe_fingerprint,
                        "weather_city": rec.weather_city,
                        "calendar_event_id": str(rec.calendar_event_id) if rec.calendar_event_id else None,
                        "status": rec.status,
                        "item_ids": rec.item_ids or [],
                        "full_payload": rec.full_payload or {},
                        "updated_at": rec.updated_at.isoformat() if rec.updated_at else None,
                    }
            except Exception as exc:
                logger.debug(f"[SuggestionCache] Physical get notice: {exc}")

        if row_data is None:
            try:
                pref = self.db.query(LearnedPreference).filter(LearnedPreference.user_id == user_id).first()
                scores = dict(pref.weather_scores or {}) if pref else {}
                bucket = scores.get("_daily_cloth_suggestions", {})
                key = f"{suggestion_date.isoformat()}_{occ_norm}"
                raw = bucket.get(key)
                if raw:
                    row_data = raw
            except Exception as exc:
                logger.debug(f"[SuggestionCache] Fallback get notice: {exc}")

        if not row_data or row_data.get("status") == "stale":
            return None

        if calendar_event_id and row_data.get("calendar_event_id") != str(calendar_event_id):
            return None

        if expected_fingerprint and row_data.get("wardrobe_fingerprint") != expected_fingerprint:
            return None

        return row_data

    def save_daily_suggestion(
        self,
        user_id: UUID,
        suggestion_date: date,
        occasion: str,
        wardrobe_fingerprint: str,
        recommendation_obj: Any,
        outfit_items: List[Clothing],
        weather_city: Optional[str] = None,
        calendar_event_id: Optional[UUID] = None,
    ) -> None:
        occ_norm = (occasion or "Everyday").strip().lower()
        payload = self.serialize_recommendation_payload(recommendation_obj, outfit_items)
        item_ids = payload.get("item_ids", [])
        rec_status = payload.get("status", "active")
        outfit_id_str = payload.get("outfit_id")
        rec_id_str = payload.get("recommendation_id")
        now_ts = datetime.now(timezone.utc)

        if self._has_physical_table():
            try:
                existing = (
                    self.db.query(DailyClothSuggestion)
                    .filter(
                        DailyClothSuggestion.user_id == user_id,
                        DailyClothSuggestion.suggestion_date == suggestion_date,
                        DailyClothSuggestion.occasion.ilike(occ_norm),
                    )
                    .first()
                )
                if existing:
                    existing.wardrobe_fingerprint = wardrobe_fingerprint
                    existing.weather_city = weather_city
                    existing.calendar_event_id = calendar_event_id
                    existing.status = rec_status
                    existing.outfit_id = UUID(outfit_id_str) if outfit_id_str else None
                    existing.recommendation_id = UUID(rec_id_str) if rec_id_str else None
                    existing.item_ids = item_ids
                    existing.full_payload = payload
                    existing.updated_at = now_ts
                else:
                    entry = DailyClothSuggestion(
                        user_id=user_id,
                        suggestion_date=suggestion_date,
                        occasion=occ_norm,
                        calendar_event_id=calendar_event_id,
                        wardrobe_fingerprint=wardrobe_fingerprint,
                        weather_city=weather_city,
                        status=rec_status,
                        outfit_id=UUID(outfit_id_str) if outfit_id_str else None,
                        recommendation_id=UUID(rec_id_str) if rec_id_str else None,
                        item_ids=item_ids,
                        full_payload=payload,
                    )
                    self.db.add(entry)
                self.db.commit()
                return
            except Exception as exc:
                self.db.rollback()
                logger.debug(f"[SuggestionCache] Physical save notice: {exc}")

        try:
            pref = self._get_or_create_pref(user_id)
            scores = dict(pref.weather_scores or {})
            bucket = dict(scores.get("_daily_cloth_suggestions", {}))
            key = f"{suggestion_date.isoformat()}_{occ_norm}"
            bucket[key] = {
                "id": rec_id_str or str(uuid.uuid4()),
                "user_id": str(user_id),
                "suggestion_date": suggestion_date.isoformat(),
                "occasion": occ_norm,
                "calendar_event_id": str(calendar_event_id) if calendar_event_id else None,
                "wardrobe_fingerprint": wardrobe_fingerprint,
                "weather_city": weather_city,
                "status": rec_status,
                "item_ids": item_ids,
                "full_payload": payload,
                "updated_at": now_ts.isoformat(),
            }
            # Bound JSONB history to most recent 20 daily entries per user
            if len(bucket) > 20:
                sorted_keys = sorted(bucket.keys(), key=lambda k: bucket[k].get("updated_at", ""), reverse=True)[:20]
                bucket = {k: bucket[k] for k in sorted_keys}
            scores["_daily_cloth_suggestions"] = bucket
            pref.weather_scores = scores
            flag_modified(pref, "weather_scores")
            self.db.commit()
        except Exception as exc:
            self.db.rollback()
            logger.debug(f"[SuggestionCache] Fallback save notice: {exc}")

    def mark_daily_worn(self, user_id: UUID, suggestion_date: date, outfit_id: Optional[UUID] = None) -> None:
        """Update cached daily suggestions when user wears today's outfit (avoids re-running ML)."""
        now_ts = datetime.now(timezone.utc)
        if self._has_physical_table():
            try:
                rows = (
                    self.db.query(DailyClothSuggestion)
                    .filter(
                        DailyClothSuggestion.user_id == user_id,
                        DailyClothSuggestion.suggestion_date == suggestion_date,
                    )
                    .all()
                )
                for row in rows:
                    if outfit_id is None or row.outfit_id == outfit_id:
                        row.status = "worn"
                        fp = dict(row.full_payload or {})
                        fp["worn_status"] = "worn"
                        row.full_payload = fp
                        row.updated_at = now_ts
                self.db.commit()
                return
            except Exception:
                self.db.rollback()

        try:
            pref = self.db.query(LearnedPreference).filter(LearnedPreference.user_id == user_id).first()
            if pref and pref.weather_scores:
                scores = dict(pref.weather_scores)
                bucket = dict(scores.get("_daily_cloth_suggestions", {}))
                prefix = suggestion_date.isoformat()
                changed = False
                for k, v in list(bucket.items()):
                    if k.startswith(prefix):
                        fp = dict(v.get("full_payload") or {})
                        if outfit_id is None or fp.get("outfit_id") == str(outfit_id):
                            updated = dict(v)
                            updated["status"] = "worn"
                            fp["worn_status"] = "worn"
                            updated["full_payload"] = fp
                            updated["updated_at"] = now_ts.isoformat()
                            bucket[k] = updated
                            changed = True
                if changed:
                    scores["_daily_cloth_suggestions"] = bucket
                    pref.weather_scores = scores
                    flag_modified(pref, "weather_scores")
                    self.db.commit()
        except Exception:
            self.db.rollback()

    def unmark_daily_worn(self, user_id: UUID, suggestion_date: date, outfit_id: Optional[UUID] = None) -> None:
        """Revert cached daily suggestions back to active/suggested when user undoes a wear action."""
        now_ts = datetime.now(timezone.utc)
        if self._has_physical_table():
            try:
                rows = (
                    self.db.query(DailyClothSuggestion)
                    .filter(
                        DailyClothSuggestion.user_id == user_id,
                        DailyClothSuggestion.suggestion_date == suggestion_date,
                    )
                    .all()
                )
                for row in rows:
                    if outfit_id is None or row.outfit_id == outfit_id:
                        if row.status == "worn":
                            row.status = "active"
                        fp = dict(row.full_payload or {})
                        fp["worn_status"] = "suggested"
                        row.full_payload = fp
                        row.updated_at = now_ts
                self.db.commit()
                return
            except Exception:
                self.db.rollback()

        try:
            pref = self.db.query(LearnedPreference).filter(LearnedPreference.user_id == user_id).first()
            if pref and pref.weather_scores:
                scores = dict(pref.weather_scores)
                bucket = dict(scores.get("_daily_cloth_suggestions", {}))
                prefix = suggestion_date.isoformat()
                changed = False
                for k, v in list(bucket.items()):
                    if k.startswith(prefix):
                        fp = dict(v.get("full_payload") or {})
                        if outfit_id is None or fp.get("outfit_id") == str(outfit_id):
                            updated = dict(v)
                            if updated.get("status") == "worn":
                                updated["status"] = "active"
                            fp["worn_status"] = "suggested"
                            updated["full_payload"] = fp
                            updated["updated_at"] = now_ts.isoformat()
                            bucket[k] = updated
                            changed = True
                if changed:
                    scores["_daily_cloth_suggestions"] = bucket
                    pref.weather_scores = scores
                    flag_modified(pref, "weather_scores")
                    self.db.commit()
        except Exception:
            self.db.rollback()

    def invalidate_user_caches(self, user_id: UUID) -> None:
        """Mark cached daily suggestions stale and invalidate user-scoped Redis wardrobe cache."""
        try:
            from app.services.cache_service import cache_service
            cache_service.invalidate_wardrobe(user_id)
        except Exception:
            pass
        now_ts = datetime.now(timezone.utc)
        if self._has_physical_table():
            try:
                self.db.query(DailyClothSuggestion).filter(
                    DailyClothSuggestion.user_id == user_id,
                    DailyClothSuggestion.status.in_(["active", "partial_outfit", "no_items"]),
                ).update({"status": "stale", "updated_at": now_ts}, synchronize_session=False)
                self.db.commit()
                return
            except Exception:
                self.db.rollback()

        try:
            pref = self.db.query(LearnedPreference).filter(LearnedPreference.user_id == user_id).first()
            if pref and pref.weather_scores:
                scores = dict(pref.weather_scores)
                bucket = dict(scores.get("_daily_cloth_suggestions", {}))
                changed = False
                for k, v in list(bucket.items()):
                    if v.get("status") != "stale":
                        updated = dict(v)
                        updated["status"] = "stale"
                        bucket[k] = updated
                        changed = True
                if changed:
                    scores["_daily_cloth_suggestions"] = bucket
                    pref.weather_scores = scores
                    flag_modified(pref, "weather_scores")
                    self.db.commit()
        except Exception:
            self.db.rollback()
