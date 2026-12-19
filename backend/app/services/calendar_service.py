from datetime import date
from typing import Optional, List, Dict, Any
from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.models.calendar_event import CalendarEvent
from app.models.outfit import Outfit
from app.models.recommendation import Recommendation
from app.repositories.calendar_repository import CalendarRepository
from app.schemas.calendar import (
    CalendarEventCreate,
    CalendarEventUpdate,
    ScheduleRecommendationRequest,
    EventContextUpdateRequest,
    DayAgendaSummaryResponse,
)
from app.services.event_context_service import EventContextService


class CalendarService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = CalendarRepository(db)

    def list_events(
        self,
        user_id: UUID,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        status_filter: Optional[str] = None,
        source_filter: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[CalendarEvent]:
        events = self.repo.list_for_user(
            user_id=user_id, start_date=start_date, end_date=end_date,
            status=status_filter, source=source_filter, limit=offset + limit, offset=0,
        )
        if source_filter != "google" and status_filter in (None, "completed"):
            from app.models.clothing import Clothing
            from app.repositories.laundry_repository import LaundryRepository
            from app.models.wear_history import WearHistory
            from datetime import datetime, timedelta, timezone
            from sqlalchemy.orm import joinedload

            # Project confirmed wears without creating additional planned events.
            seen = {(e.event_date, e.outfit_id) for e in events if e.status == "completed"}
            if self.repo._has_table:
                history = self.db.query(WearHistory).options(
                    joinedload(WearHistory.outfit).joinedload(Outfit.clothing_items)
                ).filter(WearHistory.user_id == user_id, WearHistory.outfit_id.isnot(None))
                if start_date:
                    history = history.filter(WearHistory.worn_at >= datetime.combine(start_date, datetime.min.time(), timezone.utc))
                if end_date:
                    history = history.filter(WearHistory.worn_at < datetime.combine(end_date + timedelta(days=1), datetime.min.time(), timezone.utc))
                for entry in history.order_by(WearHistory.worn_at).limit(offset + limit).all():
                    key = (entry.worn_date, entry.outfit_id)
                    if key in seen or not entry.outfit or entry.outfit.user_id != user_id:
                        continue
                    seen.add(key)
                    label = entry.occasion or entry.outfit.occasion or "Everyday"
                    event = CalendarEvent(id=entry.id, user_id=user_id, event_date=entry.worn_date,
                        event_type="outfit_worn", event_source="tailorbird", status="completed",
                        title=f"Worn: {label}", occasion=label, outfit_id=entry.outfit_id,
                        created_at=entry.created_at, updated_at=entry.created_at, is_all_day=True)
                    event.__dict__["outfit"] = entry.outfit
                    events.append(event)
            logs = LaundryRepository(self.db).get_wear_logs(user_id, start_date=start_date, end_date=end_date)
            solo = [log for log in logs if not log.outfit_id and not log.undone_at]
            if solo:
                names = dict(self.db.query(Clothing.id, Clothing.name).filter(
                    Clothing.user_id == user_id, Clothing.id.in_([log.item_id for log in solo])).all())
                for log in solo:
                    if log.item_id not in names:
                        continue
                    event = CalendarEvent(id=log.id, user_id=user_id, event_date=log.worn_on,
                        event_type="garment_worn", event_source="tailorbird", status="completed",
                        title=f"Worn: {names[log.item_id] or 'Garment'}", is_all_day=True,
                        created_at=log.created_at, updated_at=log.created_at)
                    event.worn_item_id = log.item_id
                    events.append(event)
            events.sort(key=lambda e: (e.event_date, str(e.start_time or "24"), str(e.id)))
        return events[offset:offset + limit]

    def get_event(self, event_id: UUID, user_id: UUID) -> CalendarEvent:
        event = self.repo.get_by_id(event_id, user_id=user_id)
        if not event:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Calendar event not found",
            )
        if event.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this calendar event",
            )
        return event

    def create_event(self, user_id: UUID, event_in: CalendarEventCreate) -> CalendarEvent:
        data = event_in.model_dump()
        outfit_id = data.get("outfit_id")
        if outfit_id:
            outfit = self.db.query(Outfit).filter(Outfit.id == outfit_id).first()
            if not outfit or outfit.user_id != user_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Outfit not found or does not belong to user",
                )

        # Automatically classify context if not provided
        if not data.get("inferred_occasion"):
            ctx = EventContextService.classify_event_context(
                title=data.get("title") or data.get("occasion") or "Planned Outfit",
                description=data.get("notes") or data.get("description"),
                location=data.get("location"),
                start_time=data.get("start_time"),
                is_all_day=data.get("is_all_day", False),
            )
            data["inferred_occasion"] = ctx["occasion"]
            data["inferred_formality"] = ctx["formality"]
            data["inferred_dress_code"] = ctx["dress_code"]
            data["inferred_context"] = ctx

        return self.repo.create(user_id=user_id, **data)

    def update_event(self, event_id: UUID, user_id: UUID, update_in: CalendarEventUpdate) -> CalendarEvent:
        event = self.get_event(event_id, user_id)
        data = update_in.model_dump(exclude_unset=True)

        outfit_id = data.get("outfit_id")
        if outfit_id:
            outfit = self.db.query(Outfit).filter(Outfit.id == outfit_id).first()
            if not outfit or outfit.user_id != user_id:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Outfit not found or does not belong to user",
                )

        return self.repo.update(event, **data)

    def update_event_context(
        self, event_id: UUID, user_id: UUID, req: EventContextUpdateRequest
    ) -> CalendarEvent:
        """Allows user to override or refine inferred fashion context for an event."""
        event = self.get_event(event_id, user_id)
        updates: Dict[str, Any] = {}
        if req.occasion is not None:
            updates["occasion"] = req.occasion
            updates["inferred_occasion"] = req.occasion
        if req.dress_code is not None:
            updates["inferred_dress_code"] = req.dress_code
        if req.formality is not None:
            updates["inferred_formality"] = req.formality
        if req.notes is not None:
            updates["notes"] = req.notes

        curr_ctx = dict(event.inferred_context or {})
        curr_ctx["is_user_overridden"] = True
        if req.occasion is not None:
            curr_ctx["occasion"] = req.occasion
        if req.dress_code is not None:
            curr_ctx["dress_code"] = req.dress_code
        if req.formality is not None:
            curr_ctx["formality"] = req.formality
        updates["inferred_context"] = curr_ctx

        return self.repo.update(event, **updates)

    def delete_event(self, event_id: UUID, user_id: UUID) -> None:
        event = self.get_event(event_id, user_id)
        self.repo.delete(event)

    def get_day_agenda(self, user_id: UUID, target_date: date) -> Dict[str, Any]:
        """
        Retrieves all events scheduled on target_date and performs multi-event context analysis.
        Identifies whether a unified outfit transitions well or an outfit change is recommended.
        """
        day_events = self.list_events(
            user_id=user_id,
            start_date=target_date,
            end_date=target_date,
            limit=50,
        )
        analysis = EventContextService.analyze_day_events(day_events)
        return {
            "date": target_date,
            "event_count": len(day_events),
            "events": day_events,
            "is_outfit_change_recommended": analysis["is_outfit_change_recommended"],
            "reason": analysis["reason"],
            "suggested_overall_occasion": analysis["suggested_overall_occasion"],
            "suggested_dress_code": analysis["suggested_dress_code"],
            "formality_range": analysis["formality_range"],
        }

    def schedule_recommendation(
        self, user_id: UUID, recommendation_id: UUID, req: ScheduleRecommendationRequest
    ) -> CalendarEvent:
        """
        Idempotently schedules an AI recommendation as a planned calendar event.
        Does NOT increment clothing wear_count. Does NOT create wear_history.
        """
        rec = (
            self.db.query(Recommendation)
            .filter(Recommendation.id == recommendation_id)
            .first()
        )
        if not rec:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Recommendation not found",
            )
        if rec.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot schedule another user's recommendation",
            )

        # Idempotency check: see if already scheduled for that target date
        existing = self.repo.get_by_recommendation_and_date(
            recommendation_id=recommendation_id,
            event_date=req.date,
            user_id=user_id,
        )
        if existing:
            updates = {}
            if req.notes is not None:
                updates["notes"] = req.notes
            if req.occasion is not None:
                updates["occasion"] = req.occasion
                updates["inferred_occasion"] = req.occasion
            if req.time is not None:
                updates["start_time"] = req.time
            if updates:
                return self.repo.update(existing, **updates)
            return existing

        event_data = {
            "event_date": req.date,
            "start_time": req.time,
            "is_all_day": False,
            "event_type": "planned_outfit",
            "event_source": "tailorbird",
            "outfit_id": rec.outfit_id,
            "recommendation_id": rec.id,
            "occasion": req.occasion or rec.occasion or "Casual Daily",
            "inferred_occasion": req.occasion or rec.occasion or "Casual Daily",
            "notes": req.notes,
            "status": "scheduled",
        }
        return self.repo.create(user_id=user_id, **event_data)

    async def get_weekly_calendar_occasions(
        self,
        user_id: UUID,
        week_start: date,
        week_end: date,
        llm_provider: Optional[Any] = None,
    ) -> Dict[date, Dict[str, Any]]:
        """
        Fetch live Google Calendar events for [week_start, week_end] if connected,
        and classify them into per-day planner occasions via RAG + batched LLM (with rule fallback).
        Returns {} if disconnected or on any failure.
        """
        from app.services.google_calendar_service import GoogleCalendarService
        from app.services.calendar_weekly_rag_service import classify_week_events_for_planner

        raw_events = await GoogleCalendarService(self.db).fetch_week_events_for_planner(
            user_id=user_id,
            week_start=week_start,
            week_end=week_end,
        )
        if not raw_events:
            return {}
        return await classify_week_events_for_planner(
            db=self.db,
            raw_events=raw_events,
            llm_provider=llm_provider,
        )
