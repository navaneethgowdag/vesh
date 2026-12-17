from datetime import date
from typing import Optional
from uuid import UUID
from fastapi import APIRouter, Depends, Query, status, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user
from app.models.user import User
from app.schemas.weekly_plan import (
    WeeklyPlanResponse,
    WeeklyPlanDayResponse,
    WeeklyPlanGenerateRequest,
    WeeklyPlanUpdateOutfitRequest,
    WeeklyPlanUpdateStatusRequest,
)
from app.services.weekly_planner_service import WeeklyPlannerService
from app.services.job_service import JobService

router = APIRouter(prefix="/planner", tags=["planner"])


@router.get(
    "/weekly",
    response_model=Optional[WeeklyPlanResponse],
    status_code=status.HTTP_200_OK,
)
async def get_weekly_plan(
    week_start_date: Optional[date] = Query(None, description="Optional Monday week start date"),
    auto_generate: bool = Query(True, description="Automatically generate and save plan if missing in DB"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Database-first Weekly Suggestion:
    If weekly cloth plan is available in the database weekly table, fetches and returns it directly.
    Otherwise recommends for all 7 days (using calendar RAG sentiment where plans exist) and saves in DB.
    """
    service = WeeklyPlannerService(db)
    if auto_generate:
        return await service.get_or_generate_plan(user_id=current_user.id, week_start_date=week_start_date)
    return service.get_plan(user_id=current_user.id, week_start_date=week_start_date)


@router.post(
    "/weekly/generate-async",
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_weekly_plan_async(
    req: WeeklyPlanGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Asynchronous Weekly Cloth Planner dispatcher via Redis RQ.
    If weekly data already exists in database and force_regenerate is False,
    returns immediately with status='completed'. Otherwise enqueues onto Redis RQ.
    """
    service = WeeklyPlannerService(db)
    start, _ = service.get_week_boundaries(req.week_start_date)
    if not req.force_regenerate:
        existing = service.repo.get_by_week(current_user.id, start)
        if existing and getattr(existing, "days", None):
            from app.repositories.suggestion_cache_repository import compute_wardrobe_fingerprint
            current_fp = compute_wardrobe_fingerprint(db, current_user.id)
            stored_fp = getattr(existing, "wardrobe_fingerprint", None)
            if (not stored_fp or stored_fp == current_fp) and not service._plan_has_avoidable_consecutive_shirt_repeat(current_user.id, existing):
                return {
                    "job_id": "cached",
                    "status": "completed",
                    "queue_backend": "database_cache",
                    "plan": WeeklyPlanResponse.model_validate(existing),
                }

    effective_force_regen = bool(
        req.force_regenerate
        or (service.repo.get_by_week(current_user.id, start) is not None)
    )
    job_info = JobService(db).enqueue_weekly_plan_job(
        user_id=current_user.id,
        week_start_date=start.isoformat(),
        force_regenerate=effective_force_regen,
    )
    return {
        **job_info,
        "poll_url": f"/api/v1/planner/jobs/{job_info['job_id']}",
    }


@router.get("/jobs/{job_id}")
def get_weekly_planner_job_status(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Poll status/result of an asynchronous Redis RQ weekly plan job reliably."""
    state = JobService(db).get_async_recommendation_job(job_id=job_id, user_id=current_user.id)
    plan_payload = None
    if state.get("status") == "completed":
        res_meta = state.get("result") or {}
        raw_start = res_meta.get("week_start_date")
        parsed_start = None
        if isinstance(raw_start, str):
            try:
                parsed_start = date.fromisoformat(raw_start)
            except ValueError:
                parsed_start = None
        service = WeeklyPlannerService(db)
        plan = None
        raw_plan_id = res_meta.get("plan_id")
        if raw_plan_id:
            try:
                plan = service.repo.get_by_id(UUID(str(raw_plan_id)), current_user.id)
            except Exception:
                plan = None
        if plan is None:
            plan = service.get_plan(user_id=current_user.id, week_start_date=parsed_start)
        if plan is not None:
            try:
                plan_payload = WeeklyPlanResponse.model_validate(plan)
            except Exception as val_err:
                import logging
                logging.getLogger("tailorbird.rec_jobs").warning(
                    f"[PlannerJobs:StatusSerialize] Failed validating weekly plan for job={job_id}: {val_err}"
                )
                return {
                    "job_id": state.get("job_id", job_id),
                    "user_id": state.get("user_id"),
                    "job_type": state.get("job_type", "weekly_plan"),
                    "status": "failed",
                    "queue_backend": state.get("queue_backend"),
                    "result": state.get("result"),
                    "error_message": "Saved weekly plan could not be serialized cleanly. Please retry.",
                    "plan": None,
                }
    return {
        "job_id": state.get("job_id", job_id),
        "user_id": state.get("user_id"),
        "job_type": state.get("job_type", "weekly_plan"),
        "status": state.get("status", "queued"),
        "queue_backend": state.get("queue_backend"),
        "result": state.get("result"),
        "error_message": state.get("error_message") if state.get("status") == "failed" else None,
        "plan": plan_payload,
    }


@router.post(
    "/weekly/generate",
    response_model=WeeklyPlanResponse,
    status_code=status.HTTP_200_OK,
)
async def generate_weekly_plan(
    req: WeeklyPlanGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Generates a 7-day outfit plan using actual wardrobe, calendar events, weather forecasts,
    and colour coordination. Prevents duplicate plans unless force_regenerate is True.
    """
    service = WeeklyPlannerService(db)
    return await service.generate_weekly_plan(
        user_id=current_user.id,
        week_start_date=req.week_start_date,
        force_regenerate=req.force_regenerate,
    )


@router.post(
    "/weekly/{plan_id}/days/{day_id}/regenerate",
    response_model=WeeklyPlanDayResponse,
    status_code=status.HTTP_200_OK,
)
async def regenerate_plan_day(
    plan_id: UUID,
    day_id: UUID,
    city: Optional[str] = Query(None),
    latitude: Optional[float] = Query(None),
    longitude: Optional[float] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Regenerates a single day's outfit without modifying other days."""
    service = WeeklyPlannerService(db)
    return await service.regenerate_day(
        user_id=current_user.id,
        plan_id=plan_id,
        day_id=day_id,
        city=city,
        latitude=latitude,
        longitude=longitude,
    )


@router.put(
    "/weekly/{plan_id}/days/{day_id}/outfit",
    response_model=WeeklyPlanDayResponse,
    status_code=status.HTTP_200_OK,
)
def update_plan_day_outfit(
    plan_id: UUID,
    day_id: UUID,
    req: WeeklyPlanUpdateOutfitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Manually assigns an existing outfit or sets custom garments for a day."""
    service = WeeklyPlannerService(db)
    return service.update_day_outfit(
        user_id=current_user.id,
        plan_id=plan_id,
        day_id=day_id,
        outfit_id=req.outfit_id,
        clothing_item_ids=req.clothing_item_ids,
    )


@router.patch(
    "/weekly/{plan_id}/days/{day_id}/status",
    response_model=WeeklyPlanDayResponse,
    status_code=status.HTTP_200_OK,
)
def update_plan_day_status(
    plan_id: UUID,
    day_id: UUID,
    req: WeeklyPlanUpdateStatusRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Updates the status of a daily outfit (planned, accepted, rejected, worn).
    Marking as 'worn' updates wear history and item wear counts.
    """
    service = WeeklyPlannerService(db)
    return service.update_day_status(
        user_id=current_user.id,
        plan_id=plan_id,
        day_id=day_id,
        new_status=req.status,
    )
