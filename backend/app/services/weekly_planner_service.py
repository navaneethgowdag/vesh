"""
TailorBird Weekly Outfit Planner Service.
Generates, persists, and manages a 7-day outfit plan using the user's actual wardrobe,
calendar events, weather forecast, personalization preferences, and wear history.
"""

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


class WeeklyPlannerService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = WeeklyPlanRepository(db)
        self.calendar_repo = CalendarRepository(db)
        self.rec_service = RecommendationService(db)

    def _is_google_calendar_connected(self, user_id: UUID) -> bool:
        """Checks whether the user currently has an active Google Calendar connection."""
        try:
            from app.services.google_calendar_service import GoogleCalendarService
            conn = GoogleCalendarService(self.db)._get_connection_record(user_id)
            return bool(conn and getattr(conn, "is_connected", False))
        except Exception:
            return False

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
                resolved_formality = 0.72
            elif any(k in act_low for k in ("college", "study", "class", "university", "campus")):
                resolved_occ = "College"
                resolved_dc = resolved_dc if dc_raw else "casual"
                resolved_formality = 0.40
            elif any(k in act_low for k in ("gym", "sport", "workout", "athletic", "run", "fitness")):
                resolved_occ = "Gym"
                resolved_dc = resolved_dc if dc_raw else "athletic"
                resolved_formality = 0.15
            elif any(k in act_low for k in ("outing", "party", "dinner", "social", "date")):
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
        1. If Google Calendar is connected AND a calendar plan exists on target_date ->
           run Groq/RAG sentiment analysis on the events to select occasion & formality.
        2. If Google Calendar is connected but NO plan exists on target_date ->
           use the user's daily routine for that weekday.
        3. If Google Calendar is NOT connected ->
           use the user's daily routine directly.
        """
        if google_calendar_connected:
            events = (
                day_events
                if day_events is not None
                else self.calendar_repo.list_by_user_and_date_range(user_id, target_date, target_date)
            )
            if events:
                from app.services.calendar_sentiment_service import CalendarSentimentService
                day_sentiment = CalendarSentimentService(self.db).analyze_day_events(events, use_llm=True)
                day_sentiment["occasion_source"] = "google_calendar_sentiment"
                day_sentiment["google_calendar_connected"] = True
                day_sentiment["events"] = events
                day_sentiment["primary_event"] = events[0]
                return day_sentiment
            return self._resolve_routine_context(
                user_id, target_date, google_calendar_connected=True, user_pref=user_pref
            )

        return self._resolve_routine_context(
            user_id, target_date, google_calendar_connected=False, user_pref=user_pref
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

    async def get_or_generate_plan(
        self,
        user_id: UUID,
        week_start_date: Optional[date] = None,
        force_regenerate: bool = False,
    ) -> WeeklyPlan:
        """
        Database-first Weekly Cloth Planner:
        1. If the week's plan is available in the database weekly table -> fetch & return it directly.
        2. Else -> generate 7-day plan (using RAG Calendar Sentiment per day, or default when no plan),
           save into the database, and return it.
        """
        start, _ = self.get_week_boundaries(week_start_date)
        if not force_regenerate:
            existing = self.repo.get_by_week(user_id, start)
            if existing and getattr(existing, "days", None):
                for day in existing.days:
                    if getattr(day, "outfit", None):
                        if not getattr(day.outfit, "season", None):
                            day.outfit.season = "All-Season"
                        if not getattr(day.outfit, "occasion", None):
                            day.outfit.occasion = "Casual Daily"
                return existing

        return await self.generate_weekly_plan(
            user_id=user_id,
            week_start_date=start,
            force_regenerate=force_regenerate,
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
            if not stored_fp or stored_fp == wardrobe_fp:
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
        user_city = (user_obj.location or "").strip() if user_obj and getattr(user_obj, "location", None) else "New York"
        if not user_city:
            user_city = "New York"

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

        from app.models.wear_history import WearHistory
        from app.services.rotation_policy_service import (
            compute_outfit_fingerprint,
            evaluate_candidate_rotation,
            is_small_wardrobe,
        )

        # Load recent wear history once for both prior-week rotation & per-day scoring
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

        recent_recs = self.rec_service.rec_repo.list_history(user_id, limit=20)
        small_wardrobe_mode = is_small_wardrobe(raw_items)
        google_calendar_connected = self._is_google_calendar_connected(user_id)

        events_by_date: Dict[date, List[CalendarEvent]] = {}
        if google_calendar_connected:
            try:
                week_events = self.calendar_repo.list_by_user_and_date_range(user_id, start, end)
                for ev in week_events:
                    ev_dt = getattr(ev, "event_date", None)
                    if ev_dt:
                        events_by_date.setdefault(ev_dt, []).append(ev)
            except Exception as cal_err:
                logger.warning(f"[WeeklyPlanner] Failed to batch calendar events: {cal_err}")

        db_load_ms = round((time.perf_counter() - t_db_start) * 1000.0, 2)

        # Fetch 7-day weather context ONCE outside DB writes
        t_weather_start = time.perf_counter()
        weekly_weather_map: Dict[date, Dict[str, Any]] = {}
        try:
            weekly_weather_map = await weather_service.get_weekly_forecast(city=user_city, start_date=start, days=7)
        except Exception as w_err:
            logger.warning(f"[WeeklyPlanner] Weekly weather fetch fallback for '{user_city}': {w_err}")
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

        for day_idx in range(7):
            cur_date = start + timedelta(days=day_idx)
            if cur_date in preserved_days:
                day_specs.append({"date": cur_date, "preserved": preserved_days[cur_date], "candidates": []})
                continue

            if user_items_count < 2:
                day_specs.append({"date": cur_date, "preserved": None, "needs_items": True, "candidates": []})
                continue

            t_sent = time.perf_counter()
            day_ctx = self._resolve_day_occasion_context(
                user_id=user_id,
                target_date=cur_date,
                google_calendar_connected=google_calendar_connected,
                day_events=events_by_date.get(cur_date, []) if google_calendar_connected else [],
                user_pref=user_pref,
            )
            sentiment_ms += (time.perf_counter() - t_sent) * 1000.0

            primary_event: Optional[CalendarEvent] = day_ctx.get("primary_event")
            resolved_day_occasion = day_ctx.get("occasion") or "Everyday"

            preloaded_ctx = {
                "pre_resolved_sentiment": day_ctx if day_ctx.get("has_calendar_plan") else {"has_calendar_plan": False},
                "preloaded_day_events": day_ctx.get("events") or [],
                "user": user_obj,
                "user_pref": user_pref,
                "learned_pref": learned_pref,
                "laundry_settings": laundry_settings,
                "wardrobe_fp": wardrobe_fp,
                "raw_wardrobe": raw_items,
                "recent_wears": recent_wears,
                "recent_recs": recent_recs,
                "weather_data": weekly_weather_map.get(cur_date),
                "skip_lazy_returns": True,
                "skip_active_cache_check": True,
            }

            t_cand = time.perf_counter()
            candidates: List[Any] = []
            recs: List[Any] = []
            try:
                recs = await self.rec_service.generate_recommendations(
                    user_id=user_id,
                    calendar_event_id=primary_event.id if primary_event else None,
                    recommendation_mode="calendar" if primary_event else "general",
                    occasion=resolved_day_occasion,
                    dress_code=day_ctx.get("dress_code"),
                    formality=day_ctx.get("formality"),
                    target_date=cur_date,
                    city=user_city,
                    limit=5,
                    persist_recommendations=False,
                    preloaded_context=preloaded_ctx,
                )
                candidates = [r for r in (recs or []) if getattr(r, "outfit", None) and getattr(r, "status", None) != "no_items"]
            except Exception as e:
                logger.info(f"Day {cur_date} candidate generation notice: {e}")
            candidate_gen_ms += (time.perf_counter() - t_cand) * 1000.0

            day_specs.append({
                "date": cur_date,
                "preserved": None,
                "needs_items": False,
                "day_ctx": day_ctx,
                "primary_event": primary_event,
                "occasion": resolved_day_occasion,
                "candidates": candidates,
                "empty_msg": (recs[0].empty_reason.get("message") if recs and getattr(recs[0], "empty_reason", None) else None),
            })

        # Phase 2: Bounded Beam Search (beam_width=4) over the 7-day sequence
        t_beam_start = time.perf_counter()
        BEAM_WIDTH = 4
        beams: List[Dict[str, Any]] = [{
            "score": 0.0,
            "choices": [],
            "sim_wear": dict(sim_wear_counts),
            "sim_laundry": dict(sim_laundry_until),
            "planned_items": {},
            "planned_fps": {},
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
                    if p_items:
                        p_planned_items[cur_date] = {ci.id for ci in p_items}
                        p_fp = compute_outfit_fingerprint(p_items)
                        if p_fp:
                            p_planned_fps[cur_date] = {p_fp}
                        for ci in p_items:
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

                expanded_for_beam: List[Tuple[float, Any, List[str], bool]] = []
                for allow_repeat in (False, True):
                    for cand in pool:
                        c_items = list(cand.outfit.clothing_items or [])
                        rot_ok, rot_pen, rot_reasons = evaluate_candidate_rotation(
                            candidate_items=c_items,
                            target_date=cur_date,
                            worn_items_by_date=prior_worn_items,
                            worn_fingerprints_by_date=prior_worn_fps,
                            planned_items_by_date=beam["planned_items"],
                            planned_fingerprints_by_date=beam["planned_fps"],
                            small_wardrobe_mode=small_wardrobe_mode,
                            allow_exact_repeat=allow_repeat,
                        )
                        if not rot_ok:
                            continue
                        day_score = float(getattr(cand, "score", 0.75) or 0.75) - rot_pen
                        expanded_for_beam.append((day_score, cand, rot_reasons, allow_repeat))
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
                        "repeat_limited": True,
                    })
                    continue

                expanded_for_beam.sort(key=lambda x: x[0], reverse=True)
                for day_score, cand, rot_reasons, used_repeat in expanded_for_beam[:BEAM_WIDTH]:
                    c_items = list(cand.outfit.clothing_items or [])
                    b_wear = dict(cur_wear)
                    b_laundry = dict(cur_laundry)
                    b_planned_items = dict(beam["planned_items"])
                    b_planned_fps = dict(beam["planned_fps"])
                    b_planned_items[cur_date] = {ci.id for ci in c_items}
                    c_fp = compute_outfit_fingerprint(c_items)
                    if c_fp:
                        b_planned_fps[cur_date] = {c_fp}
                    for ci in c_items:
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
                        }],
                        "sim_wear": b_wear,
                        "sim_laundry": b_laundry,
                        "planned_items": b_planned_items,
                        "planned_fps": b_planned_fps,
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
                    if spec.get("needs_items"):
                        expl_json = json.dumps({
                            "summary": "Wardrobe contains fewer than 2 items. Please add tops and bottoms.",
                            "reasons": ["Insufficient wardrobe items to formulate recommendations."],
                            "needs_items": True,
                        })
                        cal_ev_id = None
                    else:
                        empty_msg = spec.get("empty_msg") or "No clothes found for this day."
                        primary_event = spec.get("primary_event")
                        expl_json = json.dumps({
                            "summary": empty_msg,
                            "reasons": [empty_msg],
                            "needs_items": True,
                        })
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

                reasons = list(choice.get("rot_reasons") or []) + list(rec.reasons or [])
                if choice.get("used_repeat"):
                    reasons.append("Limited wardrobe variety required reusing a recent combination.")
                dedup_reasons = []
                for r in reasons:
                    if r and r not in dedup_reasons:
                        dedup_reasons.append(r)

                sentiment_meta = {
                    k: v
                    for k, v in day_ctx.items()
                    if k not in ("events", "primary_event") and not hasattr(v, "__table__")
                }
                explanation_payload = {
                    "summary": dedup_reasons[0] if dedup_reasons else day_ctx.get("rationale") or "Daily tailored outfit.",
                    "reasons": dedup_reasons[:4],
                    "score": round(float(getattr(rec, "score", 0.8) or 0.8), 2),
                    "reasoning": rec.reasoning,
                    "context": rec.context,
                    "occasion": resolved_day_occasion,
                    "occasion_source": day_ctx.get("occasion_source"),
                    "google_calendar_connected": google_calendar_connected,
                    "calendar_sentiment": sentiment_meta,
                    "routine_context": day_ctx.get("routine_entry"),
                    "wardrobe_limitation": "Small wardrobe limited full 7-day rotation." if choice.get("used_repeat") else None,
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

    async def regenerate_day(
        self,
        user_id: UUID,
        plan_id: UUID,
        day_id: UUID,
    ) -> WeeklyPlanDay:
        """
        Regenerates an individual day's outfit recommendation without altering other days.
        Preserves accepted days and respects adjacent-day rotation.
        """
        plan = self.repo.get_by_id(plan_id, user_id)
        if not plan:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Weekly plan not found.")

        target_day: Optional[WeeklyPlanDay] = None
        adjacent_garments: Set[UUID] = set()

        # Find target day and garments from adjacent days
        for idx, day in enumerate(plan.days or []):
            if day.id == day_id:
                target_day = day
                # Check previous day
                if idx > 0 and plan.days[idx - 1].outfit and plan.days[idx - 1].outfit.clothing_items:
                    adjacent_garments.update(i.id for i in plan.days[idx - 1].outfit.clothing_items)
                # Check next day
                if idx < len(plan.days) - 1 and plan.days[idx + 1].outfit and plan.days[idx + 1].outfit.clothing_items:
                    adjacent_garments.update(i.id for i in plan.days[idx + 1].outfit.clothing_items)
                break

        if not target_day:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Day not found in weekly plan.")

        # Re-run recommendation using Google Calendar sentiment (when connected & planned) or daily routine
        google_calendar_connected = self._is_google_calendar_connected(user_id)
        day_ctx = self._resolve_day_occasion_context(user_id, target_day.plan_date, google_calendar_connected)
        primary_event = day_ctx.get("primary_event")
        resolved_day_occasion = day_ctx.get("occasion") or "Everyday"

        user_obj = self.db.query(User).filter(User.id == user_id).first()
        user_city = (user_obj.location or "").strip() if user_obj and getattr(user_obj, "location", None) else "New York"
        if not user_city:
            user_city = "New York"

        recs = await self.rec_service.generate_recommendations(
            user_id=user_id,
            calendar_event_id=primary_event.id if primary_event else None,
            recommendation_mode="calendar" if primary_event else "general",
            occasion=resolved_day_occasion,
            dress_code=day_ctx.get("dress_code"),
            formality=day_ctx.get("formality"),
            target_date=target_day.plan_date,
            city=user_city,
            limit=1,
            force_regenerate=True,
            item_ids_worn_yesterday=adjacent_garments,
        )

        if not recs or not recs[0].outfit:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Could not generate alternative outfit. Please add compatible items or select manually.",
            )

        rec = recs[0]
        sentiment_meta = {
            k: v for k, v in day_ctx.items() if k not in ("events", "primary_event")
        }
        target_day.outfit_id = rec.outfit.id
        target_day.outfit = rec.outfit
        target_day.calendar_event_id = primary_event.id if primary_event else None
        target_day.status = "planned"
        target_day.updated_at = datetime.now(timezone.utc)
        target_day.recommendation_explanation = json.dumps({
            "summary": rec.reasons[0] if rec.reasons else day_ctx.get("rationale") or "Regenerated daily outfit.",
            "reasons": rec.reasons,
            "score": round(rec.score, 2),
            "reasoning": rec.reasoning,
            "context": rec.context,
            "occasion": resolved_day_occasion,
            "occasion_source": day_ctx.get("occasion_source"),
            "google_calendar_connected": google_calendar_connected,
            "calendar_sentiment": sentiment_meta,
            "routine_context": day_ctx.get("routine_entry"),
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

        # Idempotently record wear history and update laundry tracking if marked worn
        if new_status == "worn" and prev_status != "worn" and target_day.outfit_id:
            try:
                self.rec_service.mark_outfit_as_worn(user_id=user_id, outfit_id=target_day.outfit_id)
                laundry_service = LaundryService(self.db)
                laundry_service.record_wear(
                    user_id=user_id,
                    outfit_id=target_day.outfit_id,
                    target_date=target_day.plan_date,
                    source="planner",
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
