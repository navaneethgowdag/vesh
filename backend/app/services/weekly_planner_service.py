"""
TailorBird Weekly Outfit Planner Service.
Generates, persists, and manages a 7-day outfit plan using the user's actual wardrobe,
calendar events, weather forecast, personalization preferences, and wear history.
"""

import asyncio
import json
import logging
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional, List, Dict, Any, Set, Tuple
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.models.weekly_plan import WeeklyPlan, WeeklyPlanDay
from app.models.outfit import Outfit
from app.models.clothing import Clothing
from app.models.calendar_event import CalendarEvent
from app.models.user import User
from app.repositories.weekly_plan_repository import WeeklyPlanRepository
from app.repositories.calendar_repository import CalendarRepository
from app.repositories.suggestion_cache_repository import compute_wardrobe_fingerprint
from app.services.recommendation_service import RecommendationService
from app.services.event_classifier_service import EventClassifierService
from app.services.weather_service import weather_service
from app.services.color_coordination_service import ColorCoordinationService
from app.services.laundry_service import LaundryService

logger = logging.getLogger(__name__)

# Configurable Weekly Optimization & Diversity Scoring Weights
WEEKLY_SCORING_CONFIG: Dict[str, Any] = {
    "weights": {
        "occasion": 0.35,
        "weather": 0.20,
        "style": 0.15,
        "color": 0.10,
        "preference": 0.10,
        "novelty": 0.10,
    },
    "penalties": {
        "consecutive_primary_garment": 0.45,
        "consecutive_top": 0.65,
        "consecutive_shoes": 0.45,
        "short_gap_shirt_repeat": 0.22,
        "repeated_primary_top": 0.42,
        "repeated_primary_bottom": 0.16,
        "repeated_one_piece": 0.42,
        "repeated_shoes": 0.22,
        "repeated_outerwear": 0.05,
        "high_similarity_threshold": 0.60,
        "high_similarity": 0.25,
        "recent_history_item": 0.12,
        "recent_rec_item": 0.10,
        "yesterday_rec_carryover": 0.18,
        "prior_worn_outfit": 0.45,
        "prior_rec_outfit": 0.35,
        "exact_repeat_fallback": 1.00,
    },
    "bonuses": {
        "underused_item_max": 0.08,
        "shirt_scarcity_max": 0.25,
        "unused_shoe_bonus": 0.12,
    },
    "beam_width": 10,
    "candidates_per_day": 24,
}


class WeeklyPlannerService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = WeeklyPlanRepository(db)
        self.calendar_repo = CalendarRepository(db)
        self.rec_service = RecommendationService(db)

    def _is_google_calendar_connected(self, user_id: UUID) -> bool:
        """Checks whether the user has an active Google Calendar connection with a stored refresh token."""
        try:
            from app.services.google_calendar_service import GoogleCalendarService
            conn = GoogleCalendarService(self.db)._get_connection_record(user_id)
            return bool(
                conn
                and getattr(conn, "is_connected", False)
                and getattr(conn, "encrypted_refresh_token", None)
            )
        except Exception:
            return False

    def _load_prior_history_context(
        self,
        user_id: UUID,
        reference_date: date,
        existing_plan: Optional[WeeklyPlan] = None,
        force_regenerate: bool = False,
    ) -> Dict[str, Any]:
        """
        Load recent WearHistory (14d), shown Recommendation history (7d), and previous
        week's planned outfits so weekly planning avoids repeating recent looks over time.
        """
        from app.models.wear_history import WearHistory
        from app.services.rotation_policy_service import (
            classify_rotation_role,
            compute_outfit_fingerprint,
        )

        primary_roles = {"primary_top", "primary_bottom", "one_piece"}
        recent_wears: List[WearHistory] = []
        prior_worn_items: Dict[date, Set[UUID]] = {}
        prior_worn_fps: Dict[date, Set[str]] = {}
        try:
            cutoff_dt = datetime.now(timezone.utc) - timedelta(days=14)
            recent_wears = (
                self.db.query(WearHistory)
                .options(joinedload(WearHistory.outfit).joinedload(Outfit.clothing_items))
                .filter(WearHistory.user_id == user_id, WearHistory.worn_at >= cutoff_dt)
                .all()
            )
            for w in recent_wears:
                if w.worn_at and w.outfit and w.outfit.clothing_items:
                    wd = w.worn_at.date()
                    prior_worn_items.setdefault(wd, set()).update(ci.id for ci in w.outfit.clothing_items)
                    fp = compute_outfit_fingerprint(w.outfit.clothing_items)
                    if fp:
                        prior_worn_fps.setdefault(wd, set()).add(fp)
        except Exception:
            pass

        recent_recs = self.rec_service.rec_repo.get_recent_history_window(
            user_id=user_id,
            window_days=7,
            reference_date=reference_date,
            limit=100,
        )

        prior_rec_items: Set[UUID] = set()
        prior_rec_fps: Set[str] = set()
        prior_rec_items_by_date: Dict[date, Set[UUID]] = {}
        week_start, week_end = self.get_week_boundaries(reference_date)

        for rec in (recent_recs or []):
            feedback_entries = list(getattr(rec, "feedback", None) or [])
            actions = {str(getattr(fb, "action", "") or "").lower() for fb in feedback_entries}
            was_shown = bool(getattr(rec, "shown_to_user", False)) or bool(actions & {"view", "like", "save", "wear", "reject", "skip"})
            if not was_shown:
                continue
            r_items = list(getattr(getattr(rec, "outfit", None), "clothing_items", None) or [])
            fp = getattr(rec, "outfit_fingerprint", None) or compute_outfit_fingerprint(r_items)
            if fp:
                prior_rec_fps.add(fp)
            rec_dt = getattr(rec, "target_date", None)
            if rec_dt is None and getattr(rec, "created_at", None):
                rec_dt = rec.created_at.date()
            for ci in r_items:
                if getattr(ci, "id", None) and classify_rotation_role(ci) in primary_roles:
                    prior_rec_items.add(ci.id)
                    if rec_dt:
                        prior_rec_items_by_date.setdefault(rec_dt, set()).add(ci.id)

        # Include previous week's active/accepted/worn days and (when regenerating) prior plan days
        plans_to_check: List[WeeklyPlan] = []
        try:
            prev_plan = self.repo.get_by_week(user_id, week_start - timedelta(days=7))
            if prev_plan:
                plans_to_check.append(prev_plan)
        except Exception:
            pass
        if force_regenerate and existing_plan:
            plans_to_check.append(existing_plan)

        for pl in plans_to_check:
            is_prev_week = (pl is not existing_plan)
            for day in (getattr(pl, "days", None) or []):
                if getattr(day, "status", None) not in ("planned", "accepted", "worn"):
                    continue
                if not getattr(day, "outfit", None) or not getattr(day.outfit, "clothing_items", None):
                    continue
                d_items = list(day.outfit.clothing_items)
                fp = compute_outfit_fingerprint(d_items)
                if fp:
                    prior_rec_fps.add(fp)
                if is_prev_week and day.plan_date and (week_start - day.plan_date).days <= 7:
                    for ci in d_items:
                        if getattr(ci, "id", None) and classify_rotation_role(ci) in primary_roles:
                            prior_rec_items.add(ci.id)
                            prior_rec_items_by_date.setdefault(day.plan_date, set()).add(ci.id)

        return {
            "recent_wears": recent_wears,
            "prior_worn_items": prior_worn_items,
            "prior_worn_fps": prior_worn_fps,
            "recent_recs": recent_recs,
            "prior_rec_items": prior_rec_items,
            "prior_rec_fps": prior_rec_fps,
            "prior_rec_items_by_date": prior_rec_items_by_date,
        }

    def _resolve_routine_context(
        self,
        user_id: UUID,
        target_date: date,
        google_calendar_connected: bool,
        user_pref: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Resolves day occasion/dress code from the user's stored daily routine for this weekday."""
        from app.core.taxonomy import normalize_occasion

        weekday_name = target_date.strftime("%A")
        if user_pref is None:
            user_pref = self.rec_service.user_repo.get_preferences(user_id)
        routine_entry: Optional[Dict[str, Any]] = None
        if user_pref and user_pref.weekly_routine:
            for r in user_pref.weekly_routine:
                if isinstance(r, dict) and str(r.get("day", "")).strip().lower() == weekday_name.lower():
                    routine_entry = r
                    break

        act = str((routine_entry or {}).get("activity") or "").strip()
        dc_raw = str((routine_entry or {}).get("dress_code") or "").strip()
        time_range = str((routine_entry or {}).get("time_range") or "").strip()

        act_low = act.lower()
        resolved_occ = "Everyday"
        resolved_dc = dc_raw.lower().replace(" ", "_") if dc_raw else "casual"
        resolved_formality = 0.35

        if routine_entry:
            if any(k in act_low for k in ("work", "office", "meeting", "corporate")):
                resolved_occ = "Office"
                resolved_dc = resolved_dc if dc_raw else "smart_casual"
                resolved_formality = 0.64 if (dc_raw and "casual" in dc_raw.lower() and "smart" not in dc_raw.lower() and "business" not in dc_raw.lower()) else 0.72
            elif any(k in act_low for k in ("college", "study", "class", "university", "campus")):
                resolved_occ = "College"
                resolved_dc = resolved_dc if dc_raw else "casual"
                resolved_formality = 0.40
            elif any(k in act_low for k in ("gym", "sport", "workout", "athletic", "run", "fitness")):
                resolved_occ = "Gym"
                resolved_dc = resolved_dc if dc_raw else "athletic"
                resolved_formality = 0.15
            elif any(k in act_low for k in ("date", "anniversary")):
                resolved_occ = "Date Night"
                resolved_dc = resolved_dc if dc_raw else "smart_casual"
                resolved_formality = 0.62
            elif any(k in act_low for k in ("party", "dinner", "celebration")):
                canon_act = normalize_occasion(act)
                resolved_occ = canon_act.display_name if canon_act else "Party"
                resolved_dc = resolved_dc if dc_raw else "party"
                resolved_formality = 0.65
            elif any(k in act_low for k in ("travel", "flight", "airport", "trip")):
                resolved_occ = "Travel"
                resolved_dc = resolved_dc if dc_raw else "casual"
                resolved_formality = 0.35
            elif any(k in act_low for k in ("outing", "social")):
                resolved_occ = "Casual Outing"
                resolved_dc = resolved_dc if dc_raw else "casual"
                resolved_formality = 0.48
            elif any(k in act_low for k in ("rest", "home", "weekend", "relax", "errand")):
                resolved_occ = "Everyday"
                resolved_dc = resolved_dc if dc_raw else "casual"
                resolved_formality = 0.28
            elif dc_raw:
                canon_dc = normalize_occasion(dc_raw)
                if canon_dc:
                    resolved_occ = canon_dc.display_name
                    resolved_formality = round((canon_dc.min_formality + canon_dc.max_formality) / 2.0, 2)
            elif act:
                canon_act = normalize_occasion(act)
                if canon_act:
                    resolved_occ = canon_act.display_name
                    resolved_formality = round((canon_act.min_formality + canon_act.max_formality) / 2.0, 2)
            occasion_source = "daily_routine"
            rationale = (
                f"Styled from your {weekday_name} daily routine"
                + (f" ({act}" + (f" · {dc_raw}" if dc_raw else "") + ")." if act else ".")
            )
        else:
            lifestyle = user_pref.lifestyle_occupation if user_pref else {}
            occ_role = str((lifestyle or {}).get("occupation") or "").lower()
            is_weekday = target_date.weekday() < 5
            if is_weekday and occ_role == "student":
                resolved_occ = "College"
                resolved_dc = "casual"
                resolved_formality = 0.40
                occasion_source = "daily_routine"
                rationale = f"Matched to your weekday student routine for {weekday_name}."
            elif is_weekday and occ_role in ("working_professional", "freelancer"):
                resolved_occ = "Office"
                resolved_dc = "smart_casual"
                resolved_formality = 0.70
                occasion_source = "daily_routine"
                rationale = f"Matched to your weekday work routine for {weekday_name}."
            else:
                occasion_source = "default"
                rationale = f"Default everyday styling for {weekday_name}."

        return {
            "has_calendar_plan": False,
            "occasion": resolved_occ,
            "sentiment": "routine",
            "mood": "routine",
            "dress_code": resolved_dc,
            "formality": round(resolved_formality, 2),
            "rationale": rationale,
            "provider": occasion_source,
            "occasion_source": occasion_source,
            "google_calendar_connected": google_calendar_connected,
            "routine_entry": routine_entry or {"day": weekday_name, "activity": act or resolved_occ, "time_range": time_range, "dress_code": dc_raw or resolved_dc},
            "events": [],
            "primary_event": None,
        }

    def _resolve_day_occasion_context(
        self,
        user_id: UUID,
        target_date: date,
        google_calendar_connected: bool,
        day_events: Optional[List[CalendarEvent]] = None,
        user_pref: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Rule for weekly recommendation occasion selection:
        1. Always check calendar events on target_date (Google Calendar or TailorBird Calendar) ->
           resolve event occasion/dress code & formality (invoking LLM only when needed).
        2. If NO calendar events exist on target_date -> fall back to user's daily routine.
        """
        events = (
            day_events
            if day_events is not None
            else self.calendar_repo.list_by_user_and_date_range(user_id, target_date, target_date)
        )
        if events:
            from app.services.calendar_sentiment_service import CalendarSentimentService
            # Use LLM sentiment only when Google Calendar is connected and events lack explicit occasion tags
            needs_llm = bool(google_calendar_connected and not any(getattr(ev, "occasion", None) for ev in events))
            day_sentiment = CalendarSentimentService(self.db).analyze_day_events(events, use_llm=needs_llm)
            day_sentiment["occasion_source"] = "google_calendar_sentiment" if google_calendar_connected else "calendar_event"
            day_sentiment["google_calendar_connected"] = google_calendar_connected
            day_sentiment["events"] = events
            day_sentiment["primary_event"] = events[0]
            return day_sentiment

        return self._resolve_routine_context(
            user_id, target_date, google_calendar_connected=google_calendar_connected, user_pref=user_pref
        )

    @staticmethod
    def get_week_boundaries(target_date: Optional[date] = None) -> Tuple[date, date]:
        """Calculates Monday-to-Sunday boundaries for target date (defaulting to today)."""
        ref = target_date or date.today()
        # Monday is 0
        start = ref - timedelta(days=ref.weekday())
        end = start + timedelta(days=6)
        return start, end

    def get_plan(self, user_id: UUID, week_start_date: Optional[date] = None) -> Optional[WeeklyPlan]:
        """Retrieves weekly plan from database for user."""
        start, _ = self.get_week_boundaries(week_start_date)
        plan = self.repo.get_by_week(user_id, start)
        if not plan and not week_start_date:
            plan = self.repo.get_active_or_latest(user_id)
        if plan and getattr(plan, "days", None):
            for day in plan.days:
                if getattr(day, "outfit", None):
                    if not getattr(day.outfit, "season", None):
                        day.outfit.season = "All-Season"
                    if not getattr(day.outfit, "occasion", None):
                        day.outfit.occasion = "Casual Daily"
        return plan

    def _plan_has_avoidable_consecutive_shirt_repeat(self, user_id: UUID, plan: Optional[WeeklyPlan]) -> bool:
        """
        Detects cached plans where two consecutive auto-planned days reuse the exact same
        shirt/top or shoes despite the user owning multiple clean eligible options (self-heals stale plans).
        """
        if not plan or not getattr(plan, "days", None):
            return False
        from app.services.rotation_policy_service import classify_rotation_role

        ordered_days = sorted(plan.days, key=lambda d: d.plan_date)
        has_consecutive_top_repeat = False
        has_consecutive_shoe_repeat = False
        prev_tops: Set[UUID] = set()
        prev_shoes: Set[UUID] = set()
        prev_auto = False

        for d in ordered_days:
            cur_auto = getattr(d, "status", None) == "planned"
            items = list(getattr(getattr(d, "outfit", None), "clothing_items", None) or [])
            cur_tops = {ci.id for ci in items if classify_rotation_role(ci) in ("primary_top", "one_piece")}
            cur_shoes = {ci.id for ci in items if classify_rotation_role(ci) == "footwear"}
            if prev_auto and cur_auto:
                if prev_tops and cur_tops and not prev_tops.isdisjoint(cur_tops):
                    has_consecutive_top_repeat = True
                if prev_shoes and cur_shoes and not prev_shoes.isdisjoint(cur_shoes):
                    has_consecutive_shoe_repeat = True
            prev_tops = cur_tops
            prev_shoes = cur_shoes
            prev_auto = cur_auto

        if not has_consecutive_top_repeat and not has_consecutive_shoe_repeat:
            return False

        raw_items = self.rec_service.wardrobe_repo.list_for_user(user_id, limit=150) or []
        if has_consecutive_top_repeat:
            clean_tops = [
                it for it in raw_items
                if classify_rotation_role(it) in ("primary_top", "one_piece")
                and not getattr(it, "review_required", False)
                and getattr(it, "laundry_status", "clean") == "clean"
            ]
            if len(clean_tops) >= 2:
                return True

        if has_consecutive_shoe_repeat:
            clean_shoes = [
                it for it in raw_items
                if classify_rotation_role(it) == "footwear"
                and not getattr(it, "review_required", False)
                and getattr(it, "laundry_status", "clean") == "clean"
            ]
            if len(clean_shoes) >= 2:
                return True

        return False

    async def get_or_generate_plan(
        self,
        user_id: UUID,
        week_start_date: Optional[date] = None,
        force_regenerate: bool = False,
    ) -> WeeklyPlan:
        """
        Database-first Weekly Cloth Planner:
        1. If the week's plan is available in the database weekly table -> fetch & return it directly.
        2. Else -> generate 7-day plan (using Calendar Events first, falling back to daily routine),
           save into the database, and return it.
        """
        start, _ = self.get_week_boundaries(week_start_date)
        effective_regen = force_regenerate
        if not force_regenerate:
            existing = self.repo.get_by_week(user_id, start)
            if existing and getattr(existing, "days", None):
                current_fp = compute_wardrobe_fingerprint(self.db, user_id)
                stored_fp = getattr(existing, "wardrobe_fingerprint", None)
                if (not stored_fp or stored_fp == current_fp) and not self._plan_has_avoidable_consecutive_shirt_repeat(user_id, existing):
                    for day in existing.days:
                        if getattr(day, "outfit", None):
                            if not getattr(day.outfit, "season", None):
                                day.outfit.season = "All-Season"
                            if not getattr(day.outfit, "occasion", None):
                                day.outfit.occasion = "Casual Daily"
                    return existing
                if (not stored_fp or stored_fp == current_fp):
                    effective_regen = True

        return await self.generate_weekly_plan(
            user_id=user_id,
            week_start_date=start,
            force_regenerate=effective_regen,
        )

    async def generate_weekly_plan(
        self,
        user_id: UUID,
        week_start_date: Optional[date] = None,
        force_regenerate: bool = False,
        job_id: Optional[str] = None,
    ) -> WeeklyPlan:
        """
        Generates or returns a 7-day outfit plan.
        - Batches wardrobe, preference, wear history, calendar, and weather fetches once per week.
        - Prevents duplicate plans unless force_regenerate is True.
        - Preserves accepted/worn daily outfits when regenerating.
        - Avoids repeating garments across consecutive days.
        - Strictly isolates user wardrobe items.
        - Persists the winning 7-day plan in one atomic commit without leaving partial/corrupted state.
        """
        t_total_start = time.perf_counter()
        t_db_start = time.perf_counter()

        start, end = self.get_week_boundaries(week_start_date)
        wardrobe_fp = compute_wardrobe_fingerprint(self.db, user_id)

        # 1. Check for existing plan for this week
        existing_plan = self.repo.get_by_week(user_id, start)
        if existing_plan and not force_regenerate:
            stored_fp = getattr(existing_plan, "wardrobe_fingerprint", None)
            if (not stored_fp or stored_fp == wardrobe_fp) and not self._plan_has_avoidable_consecutive_shirt_repeat(user_id, existing_plan):
                return existing_plan

        # Map of existing accepted/worn days to preserve and existing rows for idempotent in-place update
        preserved_days: Dict[date, WeeklyPlanDay] = {}
        existing_by_date: Dict[date, WeeklyPlanDay] = {}
        if existing_plan:
            for day in (existing_plan.days or []):
                existing_by_date[day.plan_date] = day
                if day.status in ("accepted", "worn") and day.outfit_id:
                    preserved_days[day.plan_date] = day

        # Batch-load shared user, preference, wardrobe, laundry, wear history, and calendar context ONCE
        user_obj = self.rec_service.user_repo.get_by_id(user_id)
        user_city = (user_obj.location or "").strip() if user_obj and getattr(user_obj, "location", None) else ""
        if not user_city:
            user_city = None

        user_pref = self.rec_service.user_repo.get_preferences(user_id)
        learned_pref = self.rec_service.user_repo.get_or_create_learned_preferences(user_id)

        laundry_service = LaundryService(self.db)
        laundry_service.apply_lazy_returns(user_id, start)
        laundry_settings = laundry_service.get_settings(user_id)

        raw_items = self.rec_service.wardrobe_repo.list_for_user(user_id, limit=300)
        user_items_count = len(raw_items)
        items_map: Dict[UUID, Clothing] = {i.id: i for i in raw_items}

        # Simulated state: projected wears across the 7 days without mutating DB wear_log (Rule 4.5)
        sim_wear_counts: Dict[UUID, int] = {i.id: (i.wear_count_since_wash or 0) for i in raw_items}
        sim_laundry_until: Dict[UUID, Optional[date]] = {
            i.id: i.available_from if i.laundry_status == "in_laundry" else None
            for i in raw_items
        }

        from app.services.rotation_policy_service import (
            compute_outfit_fingerprint,
            evaluate_candidate_rotation,
            is_small_wardrobe,
        )

        hist_ctx = self._load_prior_history_context(
            user_id=user_id,
            reference_date=start,
            existing_plan=existing_plan,
            force_regenerate=force_regenerate,
        )
        recent_wears = hist_ctx["recent_wears"]
        prior_worn_items = hist_ctx["prior_worn_items"]
        prior_worn_fps = hist_ctx["prior_worn_fps"]
        recent_recs = hist_ctx["recent_recs"]
        prior_rec_items = hist_ctx["prior_rec_items"]
        prior_rec_fps = hist_ctx["prior_rec_fps"]
        prior_rec_items_by_date = hist_ctx["prior_rec_items_by_date"]
        small_wardrobe_mode = is_small_wardrobe(raw_items)
        google_calendar_connected = self._is_google_calendar_connected(user_id)

        events_by_date: Dict[date, List[CalendarEvent]] = {}
        try:
            week_events = self.calendar_repo.list_by_user_and_date_range(user_id, start, end)
            for ev in week_events:
                ev_dt = getattr(ev, "event_date", None)
                if ev_dt:
                    events_by_date.setdefault(ev_dt, []).append(ev)
        except Exception as cal_err:
            logger.warning(f"[WeeklyPlanner] Failed to batch calendar events: {cal_err}")

        # Precompute multi-occasion profiles & last-worn cache ONCE across all 7 days (eliminates N+1 queries)
        from app.core.taxonomy import build_cached_occasion_profiles, clear_cached_occasion_profiles
        from app.services.rotation_policy_service import (
            classify_rotation_role,
            preload_last_worn_cache,
            clear_last_worn_cache,
        )

        build_cached_occasion_profiles(raw_items)
        preload_last_worn_cache(raw_items, recent_wears)
        # Release any read-only idle transaction snapshot before ML inference
        try:
            if not self.db.new and not self.db.dirty and not self.db.deleted:
                self.db.rollback()
        except Exception:
            pass

        db_load_ms = round((time.perf_counter() - t_db_start) * 1000.0, 2)

        # Fetch 7-day weather forecast and (when connected) live Google Calendar week occasions in parallel
        t_weather_start = time.perf_counter()
        weekly_weather_map: Dict[date, Dict[str, Any]] = {}
        calendar_week_map: Dict[date, Dict[str, Any]] = {}

        async def _fetch_weather() -> Dict[date, Dict[str, Any]]:
            return await weather_service.get_weekly_forecast(city=user_city, start_date=start, days=7)

        async def _fetch_calendar() -> Dict[date, Dict[str, Any]]:
            if not google_calendar_connected:
                return {}
            from app.services.calendar_service import CalendarService
            return await CalendarService(self.db).get_weekly_calendar_occasions(
                user_id=user_id,
                week_start=start,
                week_end=end,
            )

        weather_res, cal_res = await asyncio.gather(
            _fetch_weather(),
            _fetch_calendar(),
            return_exceptions=True,
        )
        if isinstance(weather_res, Exception):
            logger.warning(f"[WeeklyPlanner] Weekly weather fetch fallback for '{user_city}': {weather_res}")
        elif isinstance(weather_res, dict):
            weekly_weather_map = weather_res

        if isinstance(cal_res, Exception):
            logger.warning(f"[WeeklyPlanner] Calendar RAG classification skipped: {cal_res}")
        elif isinstance(cal_res, dict):
            calendar_week_map = cal_res
        weather_ms = round((time.perf_counter() - t_weather_start) * 1000.0, 2)

        plan_id_val = existing_plan.id if existing_plan else uuid.uuid4()
        plan = existing_plan or WeeklyPlan(
            id=plan_id_val,
            user_id=user_id,
            week_start_date=start,
            week_end_date=end,
            status="active",
        )
        plan.wardrobe_fingerprint = wardrobe_fp
        plan.weather_city = user_city
        plan.updated_at = datetime.now(timezone.utc)

        # Phase 1: Resolve occasion context + bounded candidate pool (up to 5/day, in-memory) for all 7 days
        day_specs: List[Dict[str, Any]] = []
        sentiment_ms = 0.0
        candidate_gen_ms = 0.0
        candidate_gen_errors: List[str] = []

        try:
            for day_idx in range(7):
                cur_date = start + timedelta(days=day_idx)
                if cur_date in preserved_days:
                    day_specs.append({"date": cur_date, "preserved": preserved_days[cur_date], "candidates": []})
                    continue

                if user_items_count < 2:
                    day_ctx = self._resolve_day_occasion_context(
                        user_id=user_id,
                        target_date=cur_date,
                        google_calendar_connected=google_calendar_connected,
                        day_events=events_by_date.get(cur_date, []),
                        user_pref=user_pref,
                    )
                    day_specs.append({
                        "date": cur_date,
                        "preserved": None,
                        "needs_items": True,
                        "day_ctx": day_ctx,
                        "primary_event": day_ctx.get("primary_event"),
                        "occasion": day_ctx.get("occasion") or "Everyday",
                        "candidates": [],
                    })
                    continue

                t_sent = time.perf_counter()
                cal_decision = calendar_week_map.get(cur_date)
                if cal_decision:
                    day_ctx = {
                        "has_calendar_plan": True,
                        "occasion": cal_decision["canonical_occasion"],
                        "raw_occasion": cal_decision["occasion"],
                        "sentiment": "calendar",
                        "mood": "calendar",
                        "dress_code": None,
                        "formality": cal_decision.get("formality"),
                        "tradition": cal_decision.get("tradition", "any"),
                        "rationale": cal_decision.get("why_line") or cal_decision.get("reason") or "",
                        "why_line": cal_decision.get("why_line"),
                        "provider": cal_decision.get("source", "llm"),
                        "occasion_source": f"google_calendar_{cal_decision.get('source', 'llm')}",
                        "google_calendar_connected": True,
                        "events": [],
                        "primary_event": None,
                        "calendar_meta": {
                            "event_title": cal_decision.get("event_title"),
                            "occasion": cal_decision["occasion"],
                            "source": cal_decision.get("source", "llm"),
                        },
                    }
                else:
                    day_ctx = self._resolve_day_occasion_context(
                        user_id=user_id,
                        target_date=cur_date,
                        google_calendar_connected=False,
                        day_events=events_by_date.get(cur_date, []),
                        user_pref=user_pref,
                    )
                    day_ctx["calendar_meta"] = {
                        "event_title": None,
                        "occasion": day_ctx.get("occasion") or "Everyday",
                        "source": "default",
                    }
                sentiment_ms += (time.perf_counter() - t_sent) * 1000.0

                primary_event: Optional[CalendarEvent] = day_ctx.get("primary_event")
                resolved_day_occasion = day_ctx.get("occasion") or "Everyday"

                # Activate Occasion Vault (Luxury Clothing) ONLY when an applicable calendar event calls for it
                # (Wedding, Reception, Gala, Festival, Traditional Ceremony) and the user has vault items.
                from app.core.taxonomy import normalize_occasion
                canon_occ_obj = normalize_occasion(resolved_day_occasion)
                canon_occ_id = canon_occ_obj.id if canon_occ_obj else resolved_day_occasion.lower()
                is_special_calendar_event = bool(day_ctx.get("has_calendar_plan")) and canon_occ_id in (
                    "wedding", "wedding_reception", "engagement", "gala", "festival", "cultural_event"
                )
                vault_pool = [it for it in raw_items if bool(getattr(it, "is_vault_item", False))]
                use_luxury_vault = is_special_calendar_event and len(vault_pool) > 0
                day_wardrobe_items = (
                    vault_pool
                    if use_luxury_vault
                    else [
                        it for it in raw_items
                        if not (
                            bool(getattr(it, "is_vault_item", False))
                            or getattr(it, "wear_tier", "daily") == "luxury_special"
                            or bool(getattr(it, "is_luxury", False))
                        )
                    ]
                )
                day_wardrobe_group = "luxury_vault" if use_luxury_vault else "daily_rotation"
                tradition_pref = day_ctx.get("tradition", "any")
                outfit_pref = tradition_pref if tradition_pref in ("western", "indian") else "any"

                preloaded_ctx = {
                    "pre_resolved_sentiment": day_ctx if day_ctx.get("has_calendar_plan") else {"has_calendar_plan": False},
                    "preloaded_day_events": day_ctx.get("events") or [],
                    "user": user_obj,
                    "user_pref": user_pref,
                    "learned_pref": learned_pref,
                    "laundry_settings": laundry_settings,
                    "wardrobe_fp": wardrobe_fp,
                    "raw_wardrobe": day_wardrobe_items,
                    "recent_wears": recent_wears,
                    "recent_recs": recent_recs,
                    "weather_data": weekly_weather_map.get(cur_date),
                    "skip_lazy_returns": True,
                    "skip_active_cache_check": True,
                    "skip_weekly_plan_check": True,
                    "skip_history_gate": True,
                    "weekly_fast_mode": True,
                    "preloaded_occ_profiles": True,
                    "preloaded_last_worn_resolved": True,
                }

                t_cand = time.perf_counter()
                candidates: List[Any] = []
                recs: List[Any] = []
                gap_reason: Optional[Dict[str, Any]] = None
                try:
                    recs = await self.rec_service.generate_recommendations(
                        user_id=user_id,
                        calendar_event_id=primary_event.id if primary_event else None,
                        recommendation_mode="calendar" if primary_event else "general",
                        occasion=resolved_day_occasion,
                        dress_code=day_ctx.get("dress_code"),
                        formality=day_ctx.get("formality"),
                        outfit_preference=outfit_pref,
                        include_luxury=use_luxury_vault,
                        wardrobe_group=day_wardrobe_group,
                        target_date=cur_date,
                        city=user_city,
                        limit=WEEKLY_SCORING_CONFIG["candidates_per_day"],
                        persist_recommendations=False,
                        preloaded_context=preloaded_ctx,
                    )
                    candidates = [r for r in (recs or []) if getattr(r, "outfit", None) and getattr(r, "status", None) != "no_items"]
                    if not candidates and recs and getattr(recs[0], "empty_reason", None):
                        gap_reason = dict(recs[0].empty_reason)
                except Exception as e:
                    logger.exception(f"[WeeklyPlanner] Day {cur_date} candidate generation failed: {e}")
                    candidate_gen_errors.append(f"{cur_date}: {e}")
                candidate_gen_ms += (time.perf_counter() - t_cand) * 1000.0

                logger.info(
                    "[WeeklyPlanner:DayCandidates] user_id=%s date=%s occasion=%s candidates=%d wardrobe_gap=%s",
                    user_id,
                    cur_date,
                    resolved_day_occasion,
                    len(candidates),
                    bool(gap_reason),
                )

                day_specs.append({
                    "date": cur_date,
                    "preserved": None,
                    "needs_items": False,
                    "day_ctx": day_ctx,
                    "primary_event": primary_event,
                    "occasion": resolved_day_occasion,
                    "candidates": candidates,
                    "gap_reason": gap_reason,
                    "empty_msg": (gap_reason.get("message") if gap_reason else None),
                })
        finally:
            clear_cached_occasion_profiles(raw_items)
            clear_last_worn_cache(raw_items)

        # Never mark a weekly plan as completed if candidate generation failed across all non-preserved days
        non_preserved_specs = [s for s in day_specs if s.get("preserved") is None and not s.get("needs_items")]
        if (
            candidate_gen_errors
            and non_preserved_specs
            and all(not s.get("candidates") and not s.get("gap_reason") for s in non_preserved_specs)
        ):
            raise RuntimeError(f"Weekly outfit candidate generation failed: {candidate_gen_errors[0]}")

        # Phase 2: Global 7-Day Beam Search (BEAM_WIDTH=8) with 5-level wardrobe-aware fallback
        # Pre-seed preserved accepted/worn days across the full week so earlier days avoid repeating
        # outfits or garments already locked later in the week (no hindsight blind spot).
        initial_planned_items: Dict[date, Set[UUID]] = {}
        initial_planned_fps: Dict[date, Set[str]] = {}
        initial_week_counts: Dict[UUID, int] = {}
        for p_date, p_day in preserved_days.items():
            p_items = list(p_day.outfit.clothing_items or []) if p_day.outfit else []
            if p_items:
                initial_planned_items[p_date] = {ci.id for ci in p_items}
                for ci in p_items:
                    initial_week_counts[ci.id] = initial_week_counts.get(ci.id, 0) + 1
                p_fp = compute_outfit_fingerprint(p_items)
                if p_fp:
                    initial_planned_fps[p_date] = {p_fp}

        # Compute per-shirt flexibility across all 7 days (how many days each shirt fits)
        # so global optimization schedules constrained shirts on their matching days first
        # and keeps versatile multi-day shirts fresh for remaining days.
        shirt_day_flexibility: Dict[UUID, int] = {}
        total_plan_days = max(1, sum(1 for s in day_specs if s.get("candidates")))
        for spec in day_specs:
            day_shirts: Set[UUID] = set()
            for cand in (spec.get("candidates") or []):
                for ci in (getattr(getattr(cand, "outfit", None), "clothing_items", None) or []):
                    if getattr(ci, "id", None) is not None and classify_rotation_role(ci) in ("primary_top", "one_piece"):
                        day_shirts.add(ci.id)
            for sid in day_shirts:
                shirt_day_flexibility[sid] = shirt_day_flexibility.get(sid, 0) + 1

        t_beam_start = time.perf_counter()
        BEAM_WIDTH = int(WEEKLY_SCORING_CONFIG.get("beam_width", 8))
        beams: List[Dict[str, Any]] = [{
            "score": 0.0,
            "choices": [],
            "sim_wear": dict(sim_wear_counts),
            "sim_laundry": dict(sim_laundry_until),
            "planned_items": initial_planned_items,
            "planned_fps": initial_planned_fps,
            "week_item_counts": initial_week_counts,
            "repeat_limited": False,
        }]

        for spec in day_specs:
            cur_date = spec["date"]
            next_beams: List[Dict[str, Any]] = []

            for beam in beams:
                # Advance simulated laundry returns for cur_date
                cur_wear = dict(beam["sim_wear"])
                cur_laundry = dict(beam["sim_laundry"])
                for it in raw_items:
                    ret_dt = cur_laundry.get(it.id)
                    if ret_dt and cur_date >= ret_dt:
                        cur_laundry[it.id] = None
                        cur_wear[it.id] = 0

                if spec.get("preserved") is not None:
                    preserved = spec["preserved"]
                    p_items = list(preserved.outfit.clothing_items or []) if preserved.outfit else []
                    p_planned_items = dict(beam["planned_items"])
                    p_planned_fps = dict(beam["planned_fps"])
                    p_week_counts = dict(beam["week_item_counts"])
                    if p_items:
                        p_planned_items[cur_date] = {ci.id for ci in p_items}
                        p_fp = compute_outfit_fingerprint(p_items)
                        if p_fp:
                            p_planned_fps[cur_date] = {p_fp}
                        for ci in p_items:
                            p_week_counts[ci.id] = p_week_counts.get(ci.id, 0) + 1
                            cur_wear[ci.id] = cur_wear.get(ci.id, 0) + 1
                            mw, wd, tl = laundry_service.get_effective_limits(ci, laundry_settings)
                            if tl and cur_wear[ci.id] >= mw:
                                cur_laundry[ci.id] = cur_date + timedelta(days=wd + 1)
                    next_beams.append({
                        "score": beam["score"] + 1.0,
                        "choices": beam["choices"] + [{"type": "preserved", "day": preserved}],
                        "sim_wear": cur_wear,
                        "sim_laundry": cur_laundry,
                        "planned_items": p_planned_items,
                        "planned_fps": p_planned_fps,
                        "week_item_counts": p_week_counts,
                        "repeat_limited": beam["repeat_limited"],
                    })
                    continue

                candidates = spec.get("candidates") or []
                if not candidates or spec.get("needs_items"):
                    next_beams.append({
                        "score": beam["score"],
                        "choices": beam["choices"] + [{"type": "empty", "spec": spec}],
                        "sim_wear": cur_wear,
                        "sim_laundry": cur_laundry,
                        "planned_items": dict(beam["planned_items"]),
                        "planned_fps": dict(beam["planned_fps"]),
                        "week_item_counts": dict(beam["week_item_counts"]),
                        "repeat_limited": beam["repeat_limited"],
                    })
                    continue

                # Filter candidates respecting simulated laundry availability on cur_date
                excluded_today: Set[UUID] = set()
                for it in raw_items:
                    if cur_laundry.get(it.id) is not None:
                        excluded_today.add(it.id)
                    else:
                        mw, _, tl = laundry_service.get_effective_limits(it, laundry_settings)
                        if tl and cur_wear.get(it.id, 0) >= mw:
                            excluded_today.add(it.id)

                avail_cands = [
                    c for c in candidates
                    if not any(ci.id in excluded_today for ci in (c.outfit.clothing_items or []))
                ]
                pool = avail_cands if avail_cands else candidates
                pool_shoes_count = len({
                    ci.id
                    for c in pool
                    for ci in (getattr(getattr(c, "outfit", None), "clothing_items", None) or [])
                    if getattr(ci, "id", None) is not None and classify_rotation_role(ci) == "footwear"
                })
                has_multiple_shoes = pool_shoes_count >= 2

                expanded_for_beam: List[Tuple[float, Any, List[str], bool, int, List[Clothing]]] = []
                # 5-Level Wardrobe-Aware Fallback Ladder:
                # Level 1: Unique complete outfit, no repeated tops/bottoms/shoes, no consecutive primary garment or shoes
                # Level 2: Unique complete outfit, shoes may repeat across week (alternate days when 2+ shoes exist), tops & bottoms unique
                # Level 3: Unique complete outfit, bottoms/shoes may repeat (alternate days when 2+ shoes exist); SHIRTS/TOPS strictly unique
                # Level 4: Limited-shirt & shoe alternating-days fallback (no consecutive tops or consecutive shoes)
                # Level 5: Last-resort fallback only if fewer than 2 options exist
                for level in (1, 2, 3, 4, 5):
                    for cand in pool:
                        ok, day_score, reused_items, rot_reasons = self._evaluate_weekly_candidate(
                            cand=cand,
                            cur_date=cur_date,
                            level=level,
                            planned_items_by_date=beam["planned_items"],
                            planned_fps_by_date=beam["planned_fps"],
                            week_item_counts=beam["week_item_counts"],
                            prior_worn_items=prior_worn_items,
                            prior_worn_fps=prior_worn_fps,
                            prior_rec_items=prior_rec_items,
                            prior_rec_fps=prior_rec_fps,
                            prior_rec_items_by_date=prior_rec_items_by_date,
                            shirt_day_flexibility=shirt_day_flexibility,
                            total_plan_days=total_plan_days,
                            has_multiple_shoes=has_multiple_shoes,
                        )
                        if not ok:
                            continue
                        expanded_for_beam.append((day_score, cand, rot_reasons, level >= 3, level, reused_items))
                    if expanded_for_beam:
                        break

                if not expanded_for_beam:
                    next_beams.append({
                        "score": beam["score"],
                        "choices": beam["choices"] + [{"type": "empty", "spec": spec}],
                        "sim_wear": cur_wear,
                        "sim_laundry": cur_laundry,
                        "planned_items": dict(beam["planned_items"]),
                        "planned_fps": dict(beam["planned_fps"]),
                        "week_item_counts": dict(beam["week_item_counts"]),
                        "repeat_limited": True,
                    })
                    continue

                expanded_for_beam.sort(key=lambda x: x[0], reverse=True)
                for day_score, cand, rot_reasons, used_repeat, fb_level, reused_items in expanded_for_beam[:BEAM_WIDTH]:
                    c_items = list(cand.outfit.clothing_items or [])
                    b_wear = dict(cur_wear)
                    b_laundry = dict(cur_laundry)
                    b_planned_items = dict(beam["planned_items"])
                    b_planned_fps = dict(beam["planned_fps"])
                    b_week_counts = dict(beam["week_item_counts"])
                    b_planned_items[cur_date] = {ci.id for ci in c_items}
                    c_fp = compute_outfit_fingerprint(c_items)
                    if c_fp:
                        b_planned_fps[cur_date] = {c_fp}
                    for ci in c_items:
                        b_week_counts[ci.id] = b_week_counts.get(ci.id, 0) + 1
                        b_wear[ci.id] = b_wear.get(ci.id, 0) + 1
                        mw, wd, tl = laundry_service.get_effective_limits(ci, laundry_settings)
                        if tl and b_wear[ci.id] >= mw:
                            b_laundry[ci.id] = cur_date + timedelta(days=wd + 1)

                    next_beams.append({
                        "score": beam["score"] + day_score,
                        "choices": beam["choices"] + [{
                            "type": "planned",
                            "spec": spec,
                            "rec": cand,
                            "rot_reasons": rot_reasons,
                            "used_repeat": used_repeat,
                            "fallback_level": fb_level,
                            "reused_items": reused_items,
                        }],
                        "sim_wear": b_wear,
                        "sim_laundry": b_laundry,
                        "planned_items": b_planned_items,
                        "planned_fps": b_planned_fps,
                        "week_item_counts": b_week_counts,
                        "repeat_limited": beam["repeat_limited"] or used_repeat,
                    })

            next_beams.sort(key=lambda b: b["score"], reverse=True)
            beams = next_beams[:BEAM_WIDTH]

        best_beam = beams[0]
        beam_search_ms = round((time.perf_counter() - t_beam_start) * 1000.0, 2)
        t_persist_start = time.perf_counter()
        new_days: List[WeeklyPlanDay] = []

        # Phase 3: Persist ONLY the winning 7-day sequence inside one atomic transaction
        try:
            for choice in best_beam["choices"]:
                if choice["type"] == "preserved":
                    new_days.append(choice["day"])
                    continue

                spec = choice["spec"]
                cur_date = spec["date"]
                existing_day = existing_by_date.get(cur_date)

                if choice["type"] == "empty":
                    occ_label = spec.get("occasion") or "Everyday"
                    if spec.get("needs_items"):
                        partial_items = [
                            {
                                "id": str(it.id),
                                "name": it.name,
                                "category": it.category,
                                "image_url": getattr(it, "image_url", None),
                            }
                            for it in raw_items
                            if getattr(it, "id", None) is not None
                        ]
                        expl_json = json.dumps({
                            "status": "WARDROBE_GAP",
                            "requested_occasion": occ_label,
                            "missing_categories": ["top", "bottom"],
                            "reason": "Wardrobe contains fewer than 2 items. Please add tops and bottoms.",
                            "suggested_additions": self.rec_service._occasion_gap_suggestions(occ_label),
                            "partial_items": partial_items,
                            "summary": "Wardrobe contains fewer than 2 items. Please add tops and bottoms.",
                            "reasons": ["Insufficient wardrobe items to formulate recommendations."],
                            "needs_items": True,
                        })
                        cal_ev_id = spec.get("primary_event").id if spec.get("primary_event") else None
                    else:
                        gap_reason = spec.get("gap_reason") or {}
                        empty_msg = spec.get("empty_msg") or f"Your wardrobe currently lacks suitable {occ_label.lower()} clothing for this occasion."
                        primary_event = spec.get("primary_event")
                        expl_json = json.dumps({
                            "status": "WARDROBE_GAP",
                            "requested_occasion": gap_reason.get("requested_occasion") or occ_label,
                            "missing_categories": gap_reason.get("missing_categories") or ["top", "bottom"],
                            "reason": gap_reason.get("reason") or empty_msg,
                            "suggested_additions": gap_reason.get("suggested_additions") or self.rec_service._occasion_gap_suggestions(occ_label),
                            "partial_items": gap_reason.get("partial_items") or [],
                            "summary": empty_msg,
                            "reasons": [empty_msg],
                            "needs_items": True,
                            "calendar": (spec.get("day_ctx") or {}).get("calendar_meta"),
                        }, default=str)
                        cal_ev_id = primary_event.id if primary_event else None

                    if existing_day:
                        existing_day.outfit_id = None
                        existing_day.outfit = None
                        existing_day.calendar_event_id = cal_ev_id
                        existing_day.status = "needs_manual_selection"
                        existing_day.recommendation_explanation = expl_json
                        existing_day.updated_at = datetime.now(timezone.utc)
                        new_days.append(existing_day)
                    else:
                        new_days.append(WeeklyPlanDay(
                            id=uuid.uuid4(),
                            weekly_plan_id=plan.id,
                            plan_date=cur_date,
                            outfit_id=None,
                            calendar_event_id=cal_ev_id,
                            status="needs_manual_selection",
                            recommendation_explanation=expl_json,
                        ))
                    continue

                rec = choice["rec"]
                day_ctx = spec["day_ctx"]
                primary_event = spec["primary_event"]
                resolved_day_occasion = spec["occasion"]
                selected_items = list(rec.outfit.clothing_items or [])

                outfit = self.rec_service.outfit_repo.create(
                    user_id=user_id,
                    clothing_item_ids=[i.id for i in selected_items],
                    name=f"{resolved_day_occasion} Look",
                    description=rec.outfit.description or f"{resolved_day_occasion} Look",
                    occasion=resolved_day_occasion,
                    season=rec.outfit.season or "All-Season",
                    commit=False,
                    items_map=items_map,
                )

                reasons = []
                if day_ctx.get("why_line"):
                    reasons.append(day_ctx["why_line"])
                reasons.extend(list(choice.get("rot_reasons") or []) + list(rec.reasons or []))
                if choice.get("used_repeat"):
                    reasons.append("Limited wardrobe variety required reusing a recent combination.")
                dedup_reasons = []
                for r in reasons:
                    if r and r not in dedup_reasons:
                        dedup_reasons.append(r)

                sentiment_meta = {
                    k: v
                    for k, v in day_ctx.items()
                    if k not in ("events", "primary_event", "calendar_meta") and not hasattr(v, "__table__")
                }
                reused_items_list = choice.get("reused_items") or []
                fb_level = int(choice.get("fallback_level", 1))
                reused_garments_payload = [
                    {"id": str(it.id), "name": it.name, "category": it.category}
                    for it in reused_items_list
                    if getattr(it, "id", None) is not None
                ]
                wardrobe_limitation_msg = None
                if fb_level >= 5:
                    wardrobe_limitation_msg = "Limited wardrobe combinations required repeating an outfit."
                elif fb_level >= 3 and reused_garments_payload:
                    names = ", ".join(g["name"] for g in reused_garments_payload[:2])
                    wardrobe_limitation_msg = f"Limited wardrobe variety required reusing {names}."
                elif fb_level == 2 and reused_garments_payload:
                    wardrobe_limitation_msg = "Footwear reused across the week due to limited shoe options."

                explanation_payload = {
                    "summary": dedup_reasons[0] if dedup_reasons else day_ctx.get("rationale") or "Daily tailored outfit.",
                    "reasons": dedup_reasons[:4],
                    "score": round(float(getattr(rec, "score", 0.8) or 0.8), 2),
                    "reasoning": rec.reasoning,
                    "context": rec.context,
                    "occasion": resolved_day_occasion,
                    "occasion_source": day_ctx.get("occasion_source"),
                    "google_calendar_connected": google_calendar_connected,
                    "calendar": day_ctx.get("calendar_meta"),
                    "calendar_sentiment": sentiment_meta,
                    "routine_context": day_ctx.get("routine_entry"),
                    "fallback_level": fb_level,
                    "reused_garments": reused_garments_payload,
                    "wardrobe_limitation": wardrobe_limitation_msg,
                }
                expl_json = json.dumps(explanation_payload, default=str)

                if existing_day:
                    existing_day.outfit_id = outfit.id
                    existing_day.outfit = outfit
                    existing_day.calendar_event_id = primary_event.id if primary_event else None
                    existing_day.status = "planned"
                    existing_day.recommendation_explanation = expl_json
                    existing_day.updated_at = datetime.now(timezone.utc)
                    new_days.append(existing_day)
                else:
                    day_entry = WeeklyPlanDay(
                        id=uuid.uuid4(),
                        weekly_plan_id=plan.id,
                        plan_date=cur_date,
                        outfit_id=outfit.id,
                        calendar_event_id=primary_event.id if primary_event else None,
                        status="planned",
                        recommendation_explanation=expl_json,
                    )
                    day_entry.outfit = outfit
                    new_days.append(day_entry)

            plan.days = new_days
            saved = self.repo.save_plan(plan)
        except Exception:
            self.db.rollback()
            raise

        persist_ms = round((time.perf_counter() - t_persist_start) * 1000.0, 2)
        total_ms = round((time.perf_counter() - t_total_start) * 1000.0, 2)
        logger.info(
            "[WeeklyTrace] job_id=%s plan_id=%s user_id=%s db_load_ms=%.2f weather_ms=%.2f sentiment_ms=%.2f candidate_gen_ms=%.2f beam_search_ms=%.2f persist_ms=%.2f total_ms=%.2f",
            job_id or "-",
            saved.id,
            user_id,
            db_load_ms,
            weather_ms,
            round(sentiment_ms, 2),
            round(candidate_gen_ms, 2),
            beam_search_ms,
            persist_ms,
            total_ms,
        )
        return saved

    @staticmethod
    def _evaluate_weekly_candidate(
        *,
        cand: Any,
        cur_date: date,
        level: int,
        planned_items_by_date: Dict[date, Set[UUID]],
        planned_fps_by_date: Dict[date, Set[str]],
        week_item_counts: Dict[UUID, int],
        prior_worn_items: Dict[date, Set[UUID]],
        prior_worn_fps: Dict[date, Set[str]],
        prior_rec_items: Optional[Set[UUID]] = None,
        prior_rec_fps: Optional[Set[str]] = None,
        prior_rec_items_by_date: Optional[Dict[date, Set[UUID]]] = None,
        shirt_day_flexibility: Optional[Dict[UUID, int]] = None,
        total_plan_days: int = 7,
        has_multiple_shoes: bool = False,
    ) -> Tuple[bool, float, List[Clothing], List[str]]:
        """
        Evaluate a candidate outfit for global 7-day beam search under a 5-level
        wardrobe-aware fallback ladder and configurable diversity weights.
        """
        from app.services.rotation_policy_service import (
            classify_rotation_role,
            compute_outfit_fingerprint,
        )

        cfg = WEEKLY_SCORING_CONFIG
        w = cfg["weights"]
        pen_cfg = cfg["penalties"]
        c_items = list(cand.outfit.clothing_items or [])
        c_ids = {ci.id for ci in c_items if getattr(ci, "id", None) is not None}
        fp = compute_outfit_fingerprint(c_items)

        # 1. Exact complete outfit repetition across ANY day in the week (hard constraint in Levels 1-4)
        all_week_fps: Set[str] = set()
        for fps in planned_fps_by_date.values():
            all_week_fps |= fps
        if fp and fp in all_week_fps and level < 5:
            return False, -1.0, [], []

        yesterday = cur_date - timedelta(days=1)
        tomorrow = cur_date + timedelta(days=1)
        adjacent_ids = (
            planned_items_by_date.get(yesterday, set())
            | planned_items_by_date.get(tomorrow, set())
            | prior_worn_items.get(yesterday, set())
            | (prior_rec_items_by_date.get(yesterday, set()) if prior_rec_items_by_date else set())
        )

        top_roles = {"primary_top", "one_piece"}
        primary_roles = {"primary_top", "primary_bottom", "one_piece"}
        repeated_tops_count = 0
        repeated_bottoms_count = 0
        repeated_shoes_count = 0
        consecutive_top = False
        consecutive_bottom = False
        consecutive_shoes = False
        reused_items: List[Clothing] = []

        for ci in c_items:
            cid = getattr(ci, "id", None)
            if not cid:
                continue
            role = classify_rotation_role(ci)
            used_in_week = week_item_counts.get(cid, 0) > 0
            if used_in_week:
                reused_items.append(ci)
            if role in top_roles:
                if cid in adjacent_ids:
                    consecutive_top = True
                if used_in_week:
                    repeated_tops_count += 1
            elif role == "primary_bottom":
                if cid in adjacent_ids:
                    consecutive_bottom = True
                if used_in_week:
                    repeated_bottoms_count += 1
            elif role == "footwear":
                if cid in adjacent_ids:
                    consecutive_shoes = True
                if used_in_week:
                    repeated_shoes_count += 1

        consecutive_primary = consecutive_top or consecutive_bottom

        # Enforce strict 5-level rotation architecture:
        # Level 1: All tops, bottoms & footwear unique across 7 days; no consecutive repeats.
        # Level 2: Footwear may repeat across week (never consecutive days when 2+ shoes exist); tops & bottoms unique.
        # Level 3: Pants/trousers & footwear may repeat (never consecutive shoes when 2+ shoes exist); SHIRTS strictly unique.
        # Level 4: Limited-shirt & shoe alternating-days fallback (no consecutive tops or consecutive shoes).
        # Level 5: Last-resort fallback only if fewer than 2 options exist.
        if level == 1:
            if consecutive_primary or consecutive_shoes or repeated_tops_count > 0 or repeated_bottoms_count > 0 or repeated_shoes_count > 0:
                return False, -1.0, [], []
        elif level == 2:
            if consecutive_primary or (has_multiple_shoes and consecutive_shoes) or repeated_tops_count > 0 or repeated_bottoms_count > 0:
                return False, -1.0, [], []
        elif level == 3:
            if consecutive_primary or (has_multiple_shoes and consecutive_shoes) or repeated_tops_count > 0:
                return False, -1.0, [], []
        elif level == 4:
            if consecutive_top or (has_multiple_shoes and consecutive_shoes):
                return False, -1.0, [], []
        # Level 4 allows limited clothing reuse (never exact outfit repeat)
        # Level 5 allows exact outfit repeat fallback only if all else fails

        # 2. Compute configurable weighted base suitability score
        sb = getattr(cand, "score_breakdown", None) or {}
        occ_score = float(sb.get("occasion_suitability", getattr(cand, "score", 0.75) or 0.75))
        wea_score = float(sb.get("weather_suitability", 0.75))
        sty_score = float(sb.get("style_compatibility", 0.75))
        col_score = float(sb.get("color_coordination", 0.75))
        prf_score = float(sb.get("preference_score", 0.65))
        nov_score = float(sb.get("diversity_score", 0.75))

        base_score = (
            w["occasion"] * occ_score
            + w["weather"] * wea_score
            + w["style"] * sty_score
            + w["color"] * col_score
            + w["preference"] * prf_score
            + w["novelty"] * nov_score
        )

        # Novelty & underused item bonus + global constrained-shirt scheduling lookahead
        unused_count = sum(1 for ci in c_items if week_item_counts.get(ci.id, 0) == 0 and (getattr(ci, "wear_count", 0) or 0) <= 2)
        if c_items:
            base_score += cfg["bonuses"]["underused_item_max"] * (unused_count / len(c_items))

        unused_shoe_bonus = float(cfg["bonuses"].get("unused_shoe_bonus", 0.12))
        if unused_shoe_bonus > 0 and any(
            classify_rotation_role(ci) == "footwear" and week_item_counts.get(ci.id, 0) == 0
            for ci in c_items
        ):
            base_score += unused_shoe_bonus

        scarcity_max = float(cfg["bonuses"].get("shirt_scarcity_max", 0.25))
        if shirt_day_flexibility and scarcity_max > 0 and total_plan_days > 1:
            top_flex_vals = [
                shirt_day_flexibility[ci.id]
                for ci in c_items
                if getattr(ci, "id", None) in shirt_day_flexibility
                and week_item_counts.get(ci.id, 0) == 0
                and classify_rotation_role(ci) in top_roles
            ]
            if top_flex_vals:
                min_flex = min(top_flex_vals)
                scarcity_ratio = max(0.0, 1.0 - (min_flex / float(total_plan_days)))
                base_score += scarcity_max * scarcity_ratio

        # 3. Repetition & similarity penalties
        penalty = 0.0
        reasons: List[str] = []

        if fp and fp in all_week_fps:
            penalty += pen_cfg["exact_repeat_fallback"]
            reasons.append("Outfit repeated due to limited wardrobe alternatives.")

        if consecutive_top:
            penalty += pen_cfg.get("consecutive_top", 0.65)
        elif consecutive_primary:
            penalty += pen_cfg["consecutive_primary_garment"]

        if consecutive_shoes:
            penalty += pen_cfg.get("consecutive_shoes", 0.45)

        # Spread shirt repetition as evenly as possible (avoid 2-day shirt gap when alternating)
        two_days_ago = cur_date - timedelta(days=2)
        two_days_ahead = cur_date + timedelta(days=2)
        near_shirt_ids = planned_items_by_date.get(two_days_ago, set()) | planned_items_by_date.get(two_days_ahead, set())
        if near_shirt_ids and any(
            ci.id in near_shirt_ids and classify_rotation_role(ci) in top_roles for ci in c_items
        ):
            penalty += pen_cfg.get("short_gap_shirt_repeat", 0.22)

        for ci in c_items:
            cid = getattr(ci, "id", None)
            if not cid:
                continue
            prior_uses = week_item_counts.get(cid, 0)
            if prior_uses > 0:
                role = classify_rotation_role(ci)
                if role == "primary_top":
                    penalty += pen_cfg["repeated_primary_top"] * prior_uses
                elif role == "primary_bottom":
                    penalty += pen_cfg["repeated_primary_bottom"] * prior_uses
                elif role == "one_piece":
                    penalty += pen_cfg["repeated_one_piece"] * prior_uses
                elif role == "footwear":
                    penalty += pen_cfg["repeated_shoes"] * prior_uses
                elif role == "reusable_layer":
                    penalty += pen_cfg["repeated_outerwear"] * prior_uses

        # High outfit similarity penalty against any already-planned day in the week
        max_sim = 0.0
        for d_dt, d_ids in planned_items_by_date.items():
            if d_dt == cur_date or not d_ids or not c_ids:
                continue
            union_len = len(c_ids | d_ids)
            if union_len > 0:
                sim = len(c_ids & d_ids) / union_len
                if sim > max_sim:
                    max_sim = sim
        if max_sim >= pen_cfg["high_similarity_threshold"]:
            penalty += pen_cfg["high_similarity"]

        # Prior 7-day wear & recommendation history penalties (avoid repeating recent daily/weekly looks)
        all_prior_worn: Set[UUID] = set()
        for w_ids in prior_worn_items.values():
            all_prior_worn |= w_ids
        all_prior_worn_fps: Set[str] = set()
        for w_fps in prior_worn_fps.values():
            all_prior_worn_fps |= w_fps

        if fp and fp in all_prior_worn_fps:
            penalty += pen_cfg.get("prior_worn_outfit", 0.45)
        elif fp and prior_rec_fps and fp in prior_rec_fps:
            penalty += pen_cfg.get("prior_rec_outfit", 0.35)

        recent_primary_hits = sum(
            1 for ci in c_items
            if ci.id in all_prior_worn and classify_rotation_role(ci) in primary_roles
        )
        if recent_primary_hits > 0:
            penalty += pen_cfg["recent_history_item"] * recent_primary_hits

        if prior_rec_items:
            recent_rec_hits = sum(
                1 for ci in c_items
                if ci.id in prior_rec_items and ci.id not in all_prior_worn and classify_rotation_role(ci) in primary_roles
            )
            if recent_rec_hits > 0:
                penalty += pen_cfg.get("recent_rec_item", 0.10) * recent_rec_hits

        if prior_rec_items_by_date:
            yest_rec_ids = prior_rec_items_by_date.get(yesterday, set())
            if yest_rec_ids and any(
                ci.id in yest_rec_ids and classify_rotation_role(ci) in primary_roles for ci in c_items
            ):
                penalty += pen_cfg.get("yesterday_rec_carryover", 0.15)

        if level == 1:
            reasons.append("Unique outfit maximizing 7-day wardrobe variety.")
        elif level == 2:
            reasons.append("Unique shirts and bottoms; footwear reused across the week.")
        elif level == 3:
            reasons.append("Unique shirt guaranteed; trousers and footwear rotated across the week.")
        elif level == 4 and reused_items:
            reasons.append("Limited shirts in wardrobe; scheduled on alternating days without back-to-back repeats.")
        elif level >= 5 and reused_items:
            reasons.append("Optimized combination balancing occasion fit and limited wardrobe variety.")

        return True, round(base_score - penalty, 4), reused_items, reasons

    async def regenerate_day(
        self,
        user_id: UUID,
        plan_id: UUID,
        day_id: UUID,
        city: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
    ) -> WeeklyPlanDay:
        """
        Regenerates an individual day's outfit recommendation without altering other days.
        Preserves accepted days and respects adjacent-day rotation.
        """
        plan = self.repo.get_by_id(plan_id, user_id)
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Weekly plan not found.")

        from app.services.rotation_policy_service import compute_outfit_fingerprint

        target_day: Optional[WeeklyPlanDay] = None
        adjacent_garments: Set[UUID] = set()
        other_planned_items: Dict[date, Set[UUID]] = {}
        other_planned_fps: Dict[date, Set[str]] = {}
        other_week_counts: Dict[UUID, int] = {}
        current_day_fp: Optional[str] = None

        # Find target day, garments from adjacent days, and full-week item/outfit usage
        for idx, day in enumerate(plan.days or []):
            if day.id == day_id:
                target_day = day
                if day.outfit and day.outfit.clothing_items:
                    current_day_fp = compute_outfit_fingerprint(day.outfit.clothing_items)
                if idx > 0 and plan.days[idx - 1].outfit and plan.days[idx - 1].outfit.clothing_items:
                    adjacent_garments.update(i.id for i in plan.days[idx - 1].outfit.clothing_items)
                if idx < len(plan.days) - 1 and plan.days[idx + 1].outfit and plan.days[idx + 1].outfit.clothing_items:
                    adjacent_garments.update(i.id for i in plan.days[idx + 1].outfit.clothing_items)
            elif day.outfit and day.outfit.clothing_items and getattr(day, "status", None) not in ("rejected", "needs_manual_selection"):
                d_items = list(day.outfit.clothing_items or [])
                other_planned_items[day.plan_date] = {i.id for i in d_items}
                for i in d_items:
                    other_week_counts[i.id] = other_week_counts.get(i.id, 0) + 1
                d_fp = compute_outfit_fingerprint(d_items)
                if d_fp:
                    other_planned_fps[day.plan_date] = {d_fp}

        if not target_day:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Day not found in weekly plan.")

        # Re-run recommendation using Google Calendar sentiment (when connected & planned) or daily routine
        google_calendar_connected = self._is_google_calendar_connected(user_id)
        day_ctx = self._resolve_day_occasion_context(user_id, target_day.plan_date, google_calendar_connected)
        primary_event = day_ctx.get("primary_event")
        resolved_day_occasion = day_ctx.get("occasion") or "Everyday"

        user_obj = self.db.query(User).filter(User.id == user_id).first()
        user_city = (user_obj.location or "").strip() if user_obj and getattr(user_obj, "location", None) else ""
        if not user_city:
            user_city = None

        recs = await self.rec_service.generate_recommendations(
            user_id=user_id,
            calendar_event_id=primary_event.id if primary_event else None,
            recommendation_mode="calendar" if primary_event else "general",
            occasion=resolved_day_occasion,
            dress_code=day_ctx.get("dress_code"),
            formality=day_ctx.get("formality"),
            target_date=target_day.plan_date,
            city=(city.strip() if isinstance(city, str) and city.strip() else user_city),
            latitude=latitude,
            longitude=longitude,
            limit=12,
            force_regenerate=True,
            item_ids_worn_yesterday=adjacent_garments,
            persist_recommendations=False,
            preloaded_context={
                "skip_history_gate": True,
                "skip_active_cache_check": True,
                "skip_weekly_plan_check": True,
                "planned_items_by_date": other_planned_items,
                "planned_fingerprints_by_date": other_planned_fps,
                "weekly_fast_mode": True,
            },
        )

        if not recs or getattr(recs[0], "status", None) == "no_items" or not getattr(recs[0], "outfit", None):
            gap_reason = (getattr(recs[0], "empty_reason", None) if recs else None) or {}
            gap_msg = gap_reason.get("message") or (
                f"Your wardrobe currently lacks suitable {resolved_day_occasion.lower()} clothing for this occasion."
            )
            gap_payload = {
                "status": "WARDROBE_GAP",
                "requested_occasion": gap_reason.get("requested_occasion") or resolved_day_occasion,
                "missing_categories": gap_reason.get("missing_categories") or ["top", "bottom"],
                "reason": gap_reason.get("reason") or gap_msg,
                "suggested_additions": gap_reason.get("suggested_additions") or self.rec_service._occasion_gap_suggestions(resolved_day_occasion),
                "partial_items": gap_reason.get("partial_items") or [],
                "summary": gap_msg,
                "reasons": [gap_msg],
                "needs_items": True,
                "occasion": resolved_day_occasion,
                "occasion_source": day_ctx.get("occasion_source"),
            }
            target_day.outfit_id = None
            target_day.outfit = None
            target_day.calendar_event_id = primary_event.id if primary_event else None
            target_day.status = "needs_manual_selection"
            target_day.updated_at = datetime.now(timezone.utc)
            target_day.recommendation_explanation = json.dumps(gap_payload, default=str)
            self.repo.save_plan(plan)
            logger.info(
                "[WeeklyPlanner:RegenerateDay] plan_id=%s day_id=%s date=%s occasion=%s status=WARDROBE_GAP",
                plan_id,
                day_id,
                target_day.plan_date,
                resolved_day_occasion,
            )
            return target_day

        # Select best candidate avoiding other days' outfits, recent history, AND current day's previous outfit
        hist_ctx = self._load_prior_history_context(
            user_id=user_id,
            reference_date=target_day.plan_date,
            existing_plan=None,
            force_regenerate=False,
        )
        valid_cands = [r for r in recs if getattr(r, "outfit", None) and getattr(r, "status", None) != "no_items"]
        chosen_rec = valid_cands[0]
        chosen_level = 1
        chosen_reused: List[Clothing] = []
        chosen_reasons: List[str] = []
        scored_options: List[Tuple[float, Any, int, List[Clothing], List[str]]] = []
        for level in (1, 2, 3, 4, 5):
            for cand in valid_cands:
                ok, sc, r_items, r_reasons = self._evaluate_weekly_candidate(
                    cand=cand,
                    cur_date=target_day.plan_date,
                    level=level,
                    planned_items_by_date=other_planned_items,
                    planned_fps_by_date=other_planned_fps,
                    week_item_counts=other_week_counts,
                    prior_worn_items=hist_ctx["prior_worn_items"],
                    prior_worn_fps=hist_ctx["prior_worn_fps"],
                    prior_rec_items=hist_ctx["prior_rec_items"],
                    prior_rec_fps=hist_ctx["prior_rec_fps"],
                    prior_rec_items_by_date=hist_ctx["prior_rec_items_by_date"],
                )
                if not ok:
                    continue
                cand_fp = compute_outfit_fingerprint(cand.outfit.clothing_items or [])
                if current_day_fp and cand_fp == current_day_fp:
                    sc -= 0.35
                scored_options.append((sc, cand, level, r_items, r_reasons))
            if scored_options:
                scored_options.sort(key=lambda x: x[0], reverse=True)
                _, chosen_rec, chosen_level, chosen_reused, chosen_reasons = scored_options[0]
                break

        rec = chosen_rec
        reused_garments_payload = [
            {"id": str(it.id), "name": it.name, "category": it.category}
            for it in chosen_reused
            if getattr(it, "id", None) is not None
        ]
        sentiment_meta = {
            k: v for k, v in day_ctx.items() if k not in ("events", "primary_event")
        }
        selected_outfit = rec.outfit
        if not hasattr(selected_outfit, "_sa_instance_state"):
            selected_items = list(getattr(selected_outfit, "clothing_items", None) or [])
            selected_outfit = self.rec_service.outfit_repo.create(
                user_id=user_id,
                clothing_item_ids=[i.id for i in selected_items],
                name=f"{resolved_day_occasion} Look",
                description=getattr(selected_outfit, "description", None) or f"{resolved_day_occasion} Look",
                occasion=resolved_day_occasion,
                season=getattr(selected_outfit, "season", None) or "All-Season",
                commit=False,
            )

        merged_reasons = list(chosen_reasons) + [r for r in (rec.reasons or []) if r not in chosen_reasons]
        target_day.outfit_id = selected_outfit.id
        target_day.outfit = selected_outfit
        target_day.calendar_event_id = primary_event.id if primary_event else None
        target_day.status = "planned"
        target_day.updated_at = datetime.now(timezone.utc)
        target_day.recommendation_explanation = json.dumps({
            "summary": merged_reasons[0] if merged_reasons else day_ctx.get("rationale") or "Regenerated daily outfit.",
            "reasons": merged_reasons[:4],
            "score": round(rec.score, 2),
            "reasoning": rec.reasoning,
            "context": rec.context,
            "occasion": resolved_day_occasion,
            "occasion_source": day_ctx.get("occasion_source"),
            "google_calendar_connected": google_calendar_connected,
            "calendar_sentiment": sentiment_meta,
            "routine_context": day_ctx.get("routine_entry"),
            "fallback_level": chosen_level,
            "reused_garments": reused_garments_payload,
            "wardrobe_limitation": (
                "Limited wardrobe variety required reusing garments across the week."
                if chosen_level >= 3 and reused_garments_payload else None
            ),
        })

        self.repo.save_plan(plan)
        return target_day

    def update_day_outfit(
        self,
        user_id: UUID,
        plan_id: UUID,
        day_id: UUID,
        outfit_id: Optional[UUID] = None,
        clothing_item_ids: Optional[List[UUID]] = None,
    ) -> WeeklyPlanDay:
        """Manually sets an alternative outfit for a specific day."""
        plan = self.repo.get_by_id(plan_id, user_id)
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Weekly plan not found.")

        target_day = next((d for d in (plan.days or []) if d.id == day_id), None)
        if not target_day:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Day not found in plan.")

        if outfit_id:
            outfit = self.db.query(Outfit).filter(Outfit.id == outfit_id, Outfit.user_id == user_id).first()
            if not outfit:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Outfit not found in your wardrobe.")
        elif clothing_item_ids:
            # Validate clothing belongs to user
            items = (
                self.db.query(Clothing)
                .filter(Clothing.id.in_(clothing_item_ids), Clothing.user_id == user_id)
                .all()
            )
            if len(items) != len(clothing_item_ids):
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="One or more items do not belong to you.")

            outfit = Outfit(
                id=uuid.uuid4(),
                user_id=user_id,
                name=f"Manual Look - {target_day.plan_date.strftime('%a %b %d')}",
                occasion="Custom",
                season="All-Season",
            )
            outfit.clothing_items = items
            self.db.add(outfit)
            self.db.commit()
            self.db.refresh(outfit)
        else:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Must provide outfit_id or clothing_item_ids.")

        target_day.outfit_id = outfit.id
        target_day.outfit = outfit
        target_day.status = "accepted"
        target_day.updated_at = datetime.now(timezone.utc)
        target_day.recommendation_explanation = json.dumps({
            "summary": "Manually selected by user.",
            "reasons": ["Custom outfit chosen from personal wardrobe."],
            "manual": True,
        })
        plan.wardrobe_fingerprint = compute_wardrobe_fingerprint(self.db, user_id)

        self.repo.save_plan(plan)
        return target_day

    def update_day_status(
        self,
        user_id: UUID,
        plan_id: UUID,
        day_id: UUID,
        new_status: str,
    ) -> WeeklyPlanDay:
        """
        Updates day status (planned, accepted, rejected, worn).
        If marked worn, records in wear history idempotently.
        """
        valid_statuses = {"planned", "accepted", "rejected", "worn", "needs_manual_selection"}
        if new_status not in valid_statuses:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid status: {new_status}")

        plan = self.repo.get_by_id(plan_id, user_id)
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Weekly plan not found.")

        target_day = next((d for d in (plan.days or []) if d.id == day_id), None)
        if not target_day:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Day not found in plan.")

        prev_status = target_day.status
        target_day.status = new_status
        target_day.updated_at = datetime.now(timezone.utc)

        # Idempotently record wear history and update laundry + calendar tracking if marked worn
        if new_status == "worn" and prev_status != "worn" and target_day.outfit_id:
            try:
                self.rec_service.mark_outfit_as_worn(
                    user_id=user_id,
                    outfit_id=target_day.outfit_id,
                    target_date=target_day.plan_date,
                )
            except Exception as e:
                logger.warning(f"Could not record wear history: {e}")
        elif prev_status == "worn" and new_status != "worn" and target_day.outfit_id:
            try:
                self.rec_service.undo_mark_outfit_as_worn(
                    user_id=user_id,
                    outfit_id=target_day.outfit_id,
                    target_date=target_day.plan_date,
                )
            except Exception as e:
                logger.warning(f"Could not undo wear history: {e}")

        plan.wardrobe_fingerprint = compute_wardrobe_fingerprint(self.db, user_id)
        self.repo.save_plan(plan)
        return target_day
