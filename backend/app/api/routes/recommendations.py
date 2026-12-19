from datetime import date
from typing import Optional, List, Dict, Any
from uuid import UUID
from fastapi import APIRouter, Depends, Query, status, HTTPException
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.schemas.recommendation import (
    RecommendationResponse,
    RecommendationGenerateRequest,
    RecommendationAcceptRequest,
    RecommendationAcceptResponse,
    RecommendationFeedbackCreate,
    RecommendationFeedbackResponse,
    OutfitWearResponse,
)
from app.schemas.calendar import ScheduleRecommendationRequest, CalendarEventResponse
from app.services.recommendation_service import RecommendationService
from app.services.feedback_service import FeedbackService
from app.services.calendar_service import CalendarService
from app.services.job_service import JobService
from app.models.user import User

router = APIRouter(prefix="/recommendations", tags=["recommendations"])


@router.post(
    "/generate",
    response_model=List[RecommendationResponse],
    status_code=status.HTTP_200_OK,
)
async def generate_recommendations(
    req: RecommendationGenerateRequest,
    city: Optional[str] = Query(None),
    latitude: Optional[float] = Query(None),
    longitude: Optional[float] = Query(None),
    limit: int = Query(1, ge=1, le=10),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Wardrobe-Based AI Outfit Recommendation Generator.
    Supports three flexible modes:
    - Path A: Calendar-assisted recommendations (optional calendar_event_id with occasion override).
    - Path B: Manual occasion-based recommendations (13 controlled occasions, date, and context).
    - Path C: General outfit recommendations (frictionless 'Suggest an outfit for me').
    """
    service = RecommendationService(db)
    resolved_limit = req.limit if req.limit is not None else limit
    effective_city = city.strip() if isinstance(city, str) and city.strip() else None
    if not effective_city and getattr(current_user, "location", None) and str(current_user.location).strip():
        effective_city = str(current_user.location).strip()

    return await service.generate_recommendations(
        user_id=current_user.id,
        calendar_event_id=req.calendar_event_id,
        recommendation_mode=req.recommendation_mode or ("calendar" if req.calendar_event_id else "general"),
        occasion=req.occasion,
        custom_occasion=req.custom_occasion,
        target_date=req.target_date,
        target_time=req.target_time,
        location_context=req.location_context,
        dress_code=req.dress_code,
        weather_preference=req.weather_preference or "automatic",
        additional_context=req.additional_context,
        excluded_item_ids=req.excluded_item_ids or [],
        preferred_item_ids=req.preferred_item_ids or [],
        outfit_preference=req.outfit_preference,
        formality=req.formality,
        preferred_colors=req.preferred_colors,
        avoided_colors=req.avoided_colors,
        specific_clothing_id=req.specific_clothing_id,
        limit=resolved_limit,
        city=effective_city,
        latitude=latitude,
        longitude=longitude,
        force_regenerate=req.force_regenerate or False,
        include_luxury=getattr(req, "include_luxury", False) or False,
        attendee_role=getattr(req, "attendee_role", "guest") or "guest",
        wardrobe_group=getattr(req, "wardrobe_group", None),
    )


@router.post(
    "/generate-async",
    status_code=status.HTTP_202_ACCEPTED,
)
async def generate_recommendations_async(
    req: RecommendationGenerateRequest,
    city: Optional[str] = Query(None),
    latitude: Optional[float] = Query(None),
    longitude: Optional[float] = Query(None),
    limit: int = Query(1, ge=1, le=10),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Asynchronous Cloth Recommendation Dispatcher using Redis RQ.
    1. If a valid un-stale daily cloth suggestion already exists in DB (when force_regenerate=False),
       returns it immediately as 'completed' without re-analyzing.
    2. Otherwise enqueues recommendation generation onto Redis RQ worker queue and returns HTTP 202 + job_id.
    """
    resolved_limit = req.limit if req.limit is not None else limit
    effective_city = city.strip() if isinstance(city, str) and city.strip() else None
    if not effective_city and getattr(current_user, "location", None) and str(current_user.location).strip():
        effective_city = str(current_user.location).strip()

    if (
        not req.force_regenerate
        and resolved_limit == 1
        and not req.preferred_item_ids
        and not req.excluded_item_ids
        and not req.specific_clothing_id
        and not getattr(req, "include_luxury", False)
        and not getattr(req, "wardrobe_group", None)
    ):
        svc = RecommendationService(db)
        occ_lookup = req.occasion or "Everyday"
        cached_rec = svc.get_active_recommendation(
            user_id=current_user.id,
            occasion=occ_lookup,
            target_date=req.target_date,
            calendar_event_id=req.calendar_event_id,
            fast_cache_only=True,
        )
        if cached_rec is not None:
            if getattr(cached_rec, "id", None):
                try:
                    svc.rec_repo.mark_shown(cached_rec.id, current_user.id)
                except Exception:
                    pass
            return {
                "job_id": "cached",
                "status": "completed",
                "queue_backend": "database_cache",
                "recommendation": RecommendationResponse.model_validate(cached_rec),
            }

    params = {
        "calendar_event_id": str(req.calendar_event_id) if req.calendar_event_id else None,
        "recommendation_mode": req.recommendation_mode or ("calendar" if req.calendar_event_id else "general"),
        "occasion": req.occasion,
        "custom_occasion": req.custom_occasion,
        "target_date": req.target_date.isoformat() if req.target_date else None,
        "target_time": req.target_time,
        "location_context": req.location_context,
        "dress_code": req.dress_code,
        "weather_preference": req.weather_preference or "automatic",
        "additional_context": req.additional_context,
        "excluded_item_ids": [str(x) for x in (req.excluded_item_ids or [])],
        "preferred_item_ids": [str(x) for x in (req.preferred_item_ids or [])],
        "outfit_preference": req.outfit_preference,
        "formality": req.formality,
        "preferred_colors": req.preferred_colors,
        "avoided_colors": req.avoided_colors,
        "specific_clothing_id": str(req.specific_clothing_id) if req.specific_clothing_id else None,
        "limit": resolved_limit,
        "city": effective_city,
        "latitude": latitude,
        "longitude": longitude,
        "force_regenerate": bool(req.force_regenerate or False),
        "include_luxury": bool(getattr(req, "include_luxury", False) or False),
        "attendee_role": getattr(req, "attendee_role", "guest") or "guest",
        "wardrobe_group": getattr(req, "wardrobe_group", None),
    }
    job_info = JobService(db).enqueue_recommendation_job(user_id=current_user.id, request_params=params)
    return {
        **job_info,
        "poll_url": f"/api/v1/recommendations/jobs/{job_info['job_id']}",
    }


@router.get("/jobs/{job_id}")
def get_recommendation_job_status(
    job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Poll status/result of an asynchronous Redis RQ cloth recommendation job safely."""
    state = JobService(db).get_async_recommendation_job(job_id=job_id, user_id=current_user.id)
    rec_payload = None
    if state.get("status") == "completed":
        res_meta = state.get("result") or {}
        occ = res_meta.get("occasion") or "Everyday"
        raw_dt = res_meta.get("target_date")
        parsed_dt = None
        if isinstance(raw_dt, str):
            try:
                parsed_dt = date.fromisoformat(raw_dt)
            except ValueError:
                parsed_dt = None
        svc = RecommendationService(db)
        rec = None
        if res_meta.get("recommendation_id"):
            try:
                rec = svc.get_recommendation(recommendation_id=UUID(res_meta["recommendation_id"]), user_id=current_user.id)
            except Exception:
                rec = None
        if rec is None:
            raw_cal_id = res_meta.get("calendar_event_id")
            cal_uuid = None
            if raw_cal_id:
                try:
                    cal_uuid = UUID(str(raw_cal_id))
                except Exception:
                    cal_uuid = None
            rec = svc.get_active_recommendation(
                user_id=current_user.id,
                occasion=occ,
                target_date=parsed_dt,
                calendar_event_id=cal_uuid,
            )
        if rec is None and res_meta.get("status") == "no_items":
            from app.services.recommendation_service import _build_readonly_recommendation_dto
            rec = _build_readonly_recommendation_dto(
                rec_id=UUID(res_meta["recommendation_id"]) if res_meta.get("recommendation_id") else current_user.id,
                user_id=current_user.id,
                outfit=None,
                occasion=occ,
                recommendation_score=0.0,
                status_val="no_items",
                can_wear=False,
                empty_reason=res_meta.get("empty_reason") or {
                    "message": "No suitable outfit is currently available from your wardrobe. Check your laundry status or add more clothing items to receive recommendations.",
                    "action": "gap_analysis",
                },
                reasons=res_meta.get("reasons") or ["No suitable outfit is currently available from your wardrobe."],
                context={"occasion": occ, "status": "no_items"},
            )
        if rec is not None:
            # Mark persisted recommendation as shown once retrieved by the authenticated user
            if res_meta.get("recommendation_id") and res_meta.get("status") != "no_items":
                svc.rec_repo.mark_shown(UUID(res_meta["recommendation_id"]), current_user.id)
                rec.shown_to_user = True
            try:
                rec_payload = RecommendationResponse.model_validate(rec)
            except Exception as val_err:
                import logging
                logging.getLogger("tailorbird.rec_jobs").warning(
                    f"[RecJobs:StatusSerialize] Failed validating recommendation for job={job_id}: {val_err}"
                )
                return {
                    **state,
                    "status": "failed",
                    "error_message": "Generated recommendation could not be serialized. Please retry.",
                    "recommendation": None,
                }
    return {
        "job_id": state.get("job_id", job_id),
        "user_id": state.get("user_id"),
        "job_type": state.get("job_type", "daily_recommendation"),
        "status": state.get("status", "queued"),
        "queue_backend": state.get("queue_backend"),
        "result": state.get("result"),
        "error_message": state.get("error_message") if state.get("status") == "failed" else None,
        "recommendation": rec_payload,
    }


@router.get("/taxonomy")
def get_occasion_taxonomy():
    """
    Returns canonical occasions grouped by parent category with formality bounds and descriptions.
    """
    from app.core.taxonomy import list_grouped_occasions, PARENT_CATEGORIES
    return {
        "parent_categories": PARENT_CATEGORIES,
        "grouped_occasions": list_grouped_occasions(),
    }


@router.get("/occasion-availability")
def get_occasion_availability(
    scope: str = Query("daily_rotation", description="'daily_rotation' or 'luxury_vault'"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Analyzes the user's actual wardrobe (or Occasion Vault) and returns which occasions
    have suitable combinations available, limited combinations, or insufficient clothing.
    """
    service = RecommendationService(db)
    return service.get_occasion_availability(user_id=current_user.id, scope=scope)


@router.get("/active", response_model=Optional[RecommendationResponse])
def get_active_recommendation(
    occasion: str = Query("Everyday"),
    target_date: Optional[date] = Query(None),
    calendar_event_id: Optional[UUID] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieves the currently active recommendation for the specified occasion and date.
    Returns 200 with recommendation payload or 200 with null when no active recommendation exists.
    """
    service = RecommendationService(db)
    resolved_occ = occasion
    try:
        from app.core.taxonomy import normalize_occasion
        canon = normalize_occasion(occasion)
        if canon and occasion.strip().lower() not in ("everyday", "general", "casual daily"):
            resolved_occ = canon.display_name
    except Exception:
        pass
    rec = service.get_active_recommendation(
        user_id=current_user.id,
        occasion=resolved_occ,
        target_date=target_date,
        calendar_event_id=calendar_event_id,
    )
    if rec and getattr(rec, "id", None) and getattr(rec, "status", None) != "no_items":
        service.rec_repo.mark_shown(rec.id, current_user.id)
    return rec


@router.get("", response_model=List[RecommendationResponse])
def list_recommendations(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List historical AI recommendations for the authenticated user."""
    service = RecommendationService(db)
    return service.list_recommendations(
        user_id=current_user.id, limit=limit, offset=offset
    )


@router.get("/daily-fit", response_model=RecommendationResponse)
async def get_daily_fit_recommendation(
    city: Optional[str] = Query(None),
    latitude: Optional[float] = Query(None),
    longitude: Optional[float] = Query(None),
    occasion: str = Query("Casual Daily"),
    variation_seed: int = Query(0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Legacy Daily Fit endpoint. Auto-associates with today's calendar event
    and generates tailored recommendations using Phase 3 engine.
    """
    effective_city = city.strip() if isinstance(city, str) and city.strip() else None
    if not effective_city and getattr(current_user, "location", None) and str(current_user.location).strip():
        effective_city = str(current_user.location).strip()
    service = RecommendationService(db)
    return await service.generate_daily_fit(
        user_id=current_user.id,
        city=effective_city,
        latitude=latitude,
        longitude=longitude,
        occasion=occasion,
        variation_seed=variation_seed,
    )


@router.post("/feedback", response_model=RecommendationFeedbackResponse)
def record_recommendation_feedback(
    feedback_in: RecommendationFeedbackCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    service = FeedbackService(db)
    fb = service.process_feedback(
        user_id=current_user.id,
        recommendation_id=feedback_in.recommendation_id,
        action=feedback_in.action,
        reason=feedback_in.reason,
        metadata=feedback_in.metadata,
    )
    return {
        "id": fb.id,
        "recommendation_id": fb.recommendation_id,
        "action": fb.action,
        "reason": fb.reason,
        "created_at": fb.created_at,
        "message": "Feedback recorded and learned preferences updated successfully",
    }


@router.get("/feedback", response_model=List[RecommendationFeedbackResponse])
def list_feedback_history(
    limit: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve recommendation feedback history for the authenticated user."""
    service = RecommendationService(db)
    feedbacks = service.get_feedback_history(user_id=current_user.id, limit=limit)
    return [
        {
            "id": f.id,
            "recommendation_id": f.recommendation_id,
            "action": f.action,
            "reason": f.reason,
            "created_at": f.created_at,
            "message": "Feedback record retrieved",
        }
        for f in feedbacks
    ]


@router.post("/{recommendation_id}/wear", response_model=OutfitWearResponse)
def mark_recommendation_as_worn(
    recommendation_id: UUID,
    target_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Phase 4: Mark a recommended outfit as worn.
    Idempotently records wear in wear_history, increments clothing wear counts,
    and updates continuous learning preferences.
    """
    rec_service = RecommendationService(db)
    rec = rec_service.get_recommendation(recommendation_id, user_id=current_user.id)
    if not rec or not rec.outfit_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recommendation or associated outfit not found",
        )
    return rec_service.mark_outfit_as_worn(
        user_id=current_user.id,
        outfit_id=rec.outfit_id,
        recommendation_id=recommendation_id,
        target_date=target_date,
        temperature=rec.temperature,
        feels_like=rec.feels_like_temperature,
        humidity=rec.humidity,
        weather_condition=rec.weather_condition,
        rain_probability=rec.rain_probability,
        occasion=rec.occasion,
        season=rec.season,
    )


@router.post("/{recommendation_id}/wear/undo", response_model=OutfitWearResponse)
def undo_recommendation_worn(
    recommendation_id: UUID,
    target_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Undo a previous 'worn' log for a recommended outfit."""
    rec_service = RecommendationService(db)
    rec = rec_service.get_recommendation(recommendation_id, user_id=current_user.id)
    if not rec or not rec.outfit_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recommendation or associated outfit not found",
        )
    return rec_service.undo_mark_outfit_as_worn(
        user_id=current_user.id,
        outfit_id=rec.outfit_id,
        recommendation_id=recommendation_id,
        target_date=target_date,
    )


@router.get("/{recommendation_id}", response_model=RecommendationResponse)
def get_recommendation(
    recommendation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve a single recommendation by its unique ID."""
    service = RecommendationService(db)
    return service.get_recommendation(
        recommendation_id=recommendation_id, user_id=current_user.id
    )


@router.post("/{recommendation_id}/accept", response_model=RecommendationAcceptResponse)
def accept_recommendation(
    recommendation_id: UUID,
    req: Optional[RecommendationAcceptRequest] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Phase 3: Accept recommendation and idempotently associate with calendar event in Neon PostgreSQL.
    """
    service = RecommendationService(db)
    cal_event_id = req.calendar_event_id if req else None
    return service.accept_recommendation(
        recommendation_id=recommendation_id,
        user_id=current_user.id,
        calendar_event_id=cal_event_id,
    )


@router.post("/{recommendation_id}/dismiss")
def dismiss_recommendation(
    recommendation_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Dismiss a recommendation."""
    service = RecommendationService(db)
    return service.dismiss_recommendation(
        recommendation_id=recommendation_id, user_id=current_user.id
    )


@router.post(
    "/{recommendation_id}/schedule",
    response_model=CalendarEventResponse,
    status_code=status.HTTP_201_CREATED,
)
def schedule_recommendation(
    recommendation_id: UUID,
    req: ScheduleRecommendationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Schedules an existing recommendation into the user's outfit calendar.
    Does NOT increment wear counts or mark outfit as worn.
    """
    service = CalendarService(db)
    return service.schedule_recommendation(
        user_id=current_user.id, recommendation_id=recommendation_id, req=req
    )
