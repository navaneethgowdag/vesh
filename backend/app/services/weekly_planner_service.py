"""
TailorBird Weekly Outfit Planner Service.
Generates, persists, and manages a 7-day outfit plan using the user's actual wardrobe,
calendar events, weather forecast, personalization preferences, and wear history.
"""

import json
import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional, List, Dict, Any, Set, Tuple
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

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
    ) -> Dict[str, Any]:
        """Resolves day occasion/dress code from the user's stored daily routine for this weekday."""
        from app.core.taxonomy import normalize_occasion

        weekday_name = target_date.strftime("%A")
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
            events = self.calendar_repo.list_by_user_and_date_range(user_id, target_date, target_date)
            if events:
                from app.services.calendar_sentiment_service import CalendarSentimentService
                day_sentiment = CalendarSentimentService(self.db).analyze_day_events(events, use_llm=True)
                day_sentiment["occasion_source"] = "google_calendar_sentiment"
                day_sentiment["google_calendar_connected"] = True
                day_sentiment["events"] = events
                day_sentiment["primary_event"] = events[0]
                return day_sentiment
            return self._resolve_routine_context(user_id, target_date, google_calendar_connected=True)

        return self._resolve_routine_context(user_id, target_date, google_calendar_connected=False)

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
    ) -> WeeklyPlan:
        """
        Generates or returns a 7-day outfit plan.
        - Prevents duplicate plans unless force_regenerate is True.
        - Preserves accepted daily outfits when regenerating.
        - Avoids repeating garments across consecutive days.
        - Strictly isolates user wardrobe items.
        - Gracefully handles insufficient wardrobe items without failing the entire week.
        """
        start, end = self.get_week_boundaries(week_start_date)
        wardrobe_fp = compute_wardrobe_fingerprint(self.db, user_id)

        # 1. Check for existing plan for this week
        existing_plan = self.repo.get_by_week(user_id, start)
        if existing_plan and not force_regenerate:
            stored_fp = getattr(existing_plan, "wardrobe_fingerprint", None)
            if not stored_fp or stored_fp == wardrobe_fp:
                return existing_plan

        # Map of existing accepted/worn days to preserve
        preserved_days: Dict[date, WeeklyPlanDay] = {}
        if existing_plan:
            for day in (existing_plan.days or []):
                if day.status in ("accepted", "worn") and day.outfit_id:
                    preserved_days[day.plan_date] = day

        # Resolve user's weather city once for the week
        user_obj = self.db.query(User).filter(User.id == user_id).first()
        user_city = (user_obj.location or "").strip() if user_obj and getattr(user_obj, "location", None) else "New York"
        if not user_city:
            user_city = "New York"

        # 2. Check wardrobe sufficiency & setup laundry wear simulation
        user_items_count = (
            self.db.query(Clothing)
            .filter(Clothing.user_id == user_id)
            .count()
        )

        laundry_service = LaundryService(self.db)
        laundry_settings = laundry_service.get_settings(user_id)
        raw_items = self.db.query(Clothing).filter(Clothing.user_id == user_id).all()

        # Simulated state: projected wears across the 7 days without mutating DB wear_log (Rule 4.5)
        sim_wear_counts: Dict[UUID, int] = {i.id: (i.wear_count_since_wash or 0) for i in raw_items}
        sim_laundry_until: Dict[UUID, Optional[date]] = {
            i.id: i.available_from if i.laundry_status == "in_laundry" else None
            for i in raw_items
        }

        plan = existing_plan or WeeklyPlan(
            id=uuid.uuid4(),
            user_id=user_id,
            week_start_date=start,
            week_end_date=end,
            status="active",
        )
        plan.wardrobe_fingerprint = wardrobe_fp
        plan.weather_city = user_city
        plan.updated_at = datetime.now(timezone.utc)

        new_days: List[WeeklyPlanDay] = []
        garments_assigned_yesterday: Set[UUID] = set()

        for day_idx in range(7):
            cur_date = start + timedelta(days=day_idx)

            # Lazy return in simulation
            for it in raw_items:
                ret_dt = sim_laundry_until.get(it.id)
                if ret_dt and cur_date >= ret_dt:
                    sim_laundry_until[it.id] = None
                    sim_wear_counts[it.id] = 0

            # Determine items excluded on cur_date due to simulated laundry limits
            simulated_excluded: Set[UUID] = set()
            for it in raw_items:
                if sim_laundry_until.get(it.id) is not None:
                    simulated_excluded.add(it.id)
                else:
                    max_wears, _, track_laundry = laundry_service.get_effective_limits(it, laundry_settings)
                    if track_laundry and sim_wear_counts.get(it.id, 0) >= max_wears:
                        simulated_excluded.add(it.id)

            # Preserve accepted day
            if cur_date in preserved_days:
                preserved = preserved_days[cur_date]
                new_days.append(preserved)
                if preserved.outfit and preserved.outfit.clothing_items:
                    garments_assigned_yesterday = {i.id for i in preserved.outfit.clothing_items}
                    for ci in preserved.outfit.clothing_items:
                        sim_wear_counts[ci.id] = sim_wear_counts.get(ci.id, 0) + 1
                        mw, wd, tl = laundry_service.get_effective_limits(ci, laundry_settings)
                        if tl and sim_wear_counts[ci.id] >= mw:
                            sim_laundry_until[ci.id] = cur_date + timedelta(days=wd + 1)
                continue

            # Day needs generation
            if user_items_count < 2:
                # Not enough items in wardrobe
                day_entry = WeeklyPlanDay(
                    id=uuid.uuid4(),
                    weekly_plan_id=plan.id,
                    plan_date=cur_date,
                    outfit_id=None,
                    status="needs_manual_selection",
                    recommendation_explanation=json.dumps({
                        "summary": "Wardrobe contains fewer than 2 items. Please add tops and bottoms.",
                        "reasons": ["Insufficient wardrobe items to formulate recommendations."],
                        "needs_items": True,
                    }),
                )
                new_days.append(day_entry)
                continue

            # Check Google Calendar connection -> Groq event sentiment if connected & planned, else user daily routine
            google_calendar_connected = self._is_google_calendar_connected(user_id)
            day_ctx = self._resolve_day_occasion_context(user_id, cur_date, google_calendar_connected)
            primary_event: Optional[CalendarEvent] = day_ctx.get("primary_event")
            resolved_day_occasion = day_ctx.get("occasion") or "Everyday"

            # Try generating recommendation for this day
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
                    limit=1,
                    item_ids_worn_yesterday=garments_assigned_yesterday,
                    excluded_item_ids=list(simulated_excluded),
                )

                if recs and recs[0].outfit and recs[0].status != "no_items":
                    rec = recs[0]
                    outfit = rec.outfit
                    sentiment_meta = {
                        k: v for k, v in day_ctx.items() if k not in ("events", "primary_event")
                    }
                    explanation_payload = {
                        "summary": rec.reasons[0] if rec.reasons else day_ctx.get("rationale") or "Daily tailored outfit.",
                        "reasons": rec.reasons,
                        "score": round(rec.score, 2),
                        "reasoning": rec.reasoning,
                        "context": rec.context,
                        "occasion": resolved_day_occasion,
                        "occasion_source": day_ctx.get("occasion_source"),
                        "google_calendar_connected": google_calendar_connected,
                        "calendar_sentiment": sentiment_meta,
                        "routine_context": day_ctx.get("routine_entry"),
                    }

                    day_entry = WeeklyPlanDay(
                        id=uuid.uuid4(),
                        weekly_plan_id=plan.id,
                        plan_date=cur_date,
                        outfit_id=outfit.id,
                        calendar_event_id=primary_event.id if primary_event else None,
                        status="planned",
                        recommendation_explanation=json.dumps(explanation_payload),
                    )
                    day_entry.outfit = outfit
                    new_days.append(day_entry)

                    # Update rotation tracker and simulated wear for next consecutive day
                    if outfit.clothing_items:
                        garments_assigned_yesterday = {i.id for i in outfit.clothing_items}
                        for ci in outfit.clothing_items:
                            sim_wear_counts[ci.id] = sim_wear_counts.get(ci.id, 0) + 1
                            mw, wd, tl = laundry_service.get_effective_limits(ci, laundry_settings)
                            if tl and sim_wear_counts[ci.id] >= mw:
                                sim_laundry_until[ci.id] = cur_date + timedelta(days=wd + 1)
                    else:
                        garments_assigned_yesterday = set()
                else:
                    # Rule 4.4a(6): Days with no valid outfit show "No clothes found" without repeating items beyond wear limits
                    empty_msg = (recs[0].empty_reason.get("message") if recs and recs[0].empty_reason else "No clothes found for this day.") if recs else "No clothes found."
                    day_entry = WeeklyPlanDay(
                        id=uuid.uuid4(),
                        weekly_plan_id=plan.id,
                        plan_date=cur_date,
                        outfit_id=None,
                        calendar_event_id=primary_event.id if primary_event else None,
                        status="needs_manual_selection",
                        recommendation_explanation=json.dumps({
                            "summary": empty_msg,
                            "reasons": [empty_msg],
                            "needs_items": True,
                        }),
                    )
                    new_days.append(day_entry)
                    garments_assigned_yesterday = set()

            except Exception as e:
                logger.info(f"Day {cur_date} recommendation needs manual selection: {e}")
                day_entry = WeeklyPlanDay(
                    id=uuid.uuid4(),
                    weekly_plan_id=plan.id,
                    plan_date=cur_date,
                    outfit_id=None,
                    calendar_event_id=primary_event.id if primary_event else None,
                    status="needs_manual_selection",
                    recommendation_explanation=json.dumps({
                        "summary": "Specific style or event constraints could not be automatically satisfied. Manual outfit selection suggested.",
                        "reasons": ["No compatible outfit combinations met the formality/dress-code requirements."],
                        "needs_items": False,
                    }),
                )
                new_days.append(day_entry)
                garments_assigned_yesterday = set()

        plan.days = new_days
        saved = self.repo.save_plan(plan)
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
