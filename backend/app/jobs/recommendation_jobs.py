"""
Asynchronous Redis RQ Worker Jobs for Daily Cloth Recommendations & Weekly Outfit Planning.

Designed for dual-mode execution:
1. Cross-process execution in `app.worker` (Redis RQ `stylesphere-default` queue).
2. In-process daemon thread fallback when no dedicated RQ worker is active.

Job status & result pointers are mirrored across PostgreSQL (`background_jobs` when present),
Redis JSON keys (`tailorbird:async_rec_job:{job_id}`), and an in-memory registry so status polling
works identically across single-process dev and multi-process production deployments.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from datetime import date, datetime, timezone
from typing import Any, Dict, Optional
from uuid import UUID

from app.core.database import SessionLocal
from app.core.redis import get_redis_client
from app.models.background_job import BackgroundJob
from app.repositories.suggestion_cache_repository import get_known_tables

logger = logging.getLogger("tailorbird.rec_jobs")

_JOB_REDIS_PREFIX = "tailorbird:async_rec_job:"
_JOB_REDIS_TTL = 3600
_IN_MEMORY_ASYNC_JOBS: Dict[str, Dict[str, Any]] = {}


def _parse_uuid_safe(val: Any) -> Optional[UUID]:
    if not val or val == "None":
        return None
    try:
        return UUID(str(val))
    except (ValueError, TypeError):
        return None


def set_async_job_state(job_id: str, state: Dict[str, Any]) -> None:
    """Persist job state to in-memory map and Redis JSON key (1h TTL)."""
    _IN_MEMORY_ASYNC_JOBS[job_id] = state
    if len(_IN_MEMORY_ASYNC_JOBS) > 250:
        # Evict oldest entries cleanly
        oldest_keys = list(_IN_MEMORY_ASYNC_JOBS.keys())[:50]
        for k in oldest_keys:
            _IN_MEMORY_ASYNC_JOBS.pop(k, None)

    client = get_redis_client()
    if client is not None:
        try:
            client.setex(f"{_JOB_REDIS_PREFIX}{job_id}", _JOB_REDIS_TTL, json.dumps(state))
        except Exception as exc:
            logger.debug(f"[RecJobs] Redis state write notice: {exc}")


def get_async_job_state(job_id: str) -> Optional[Dict[str, Any]]:
    """Read job state from Redis (cross-process) or in-memory map."""
    client = get_redis_client()
    if client is not None:
        try:
            raw = client.get(f"{_JOB_REDIS_PREFIX}{job_id}")
            if raw:
                return json.loads(raw)
        except Exception as exc:
            logger.debug(f"[RecJobs] Redis state read notice: {exc}")

    return _IN_MEMORY_ASYNC_JOBS.get(job_id)


def _update_db_job(db: Any, job_uuid: Optional[UUID], status: str, result: Optional[Dict[str, Any]] = None, error: Optional[str] = None) -> None:
    if not job_uuid:
        return
    try:
        if "background_jobs" not in get_known_tables(db):
            return
        job = db.query(BackgroundJob).filter(BackgroundJob.id == job_uuid).first()
        if job:
            job.status = status
            if result is not None:
                job.result = result
            if error is not None:
                job.error_message = error
            db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass


def process_daily_recommendation_job(
    job_id: str,
    user_id: str,
    request_params: Dict[str, Any],
    db: Optional[Any] = None,
) -> Dict[str, Any]:
    """RQ worker task that generates a daily cloth recommendation asynchronously."""
    t0 = time.time()
    should_close = False
    if db is None:
        db = SessionLocal()
        should_close = True

    job_uuid = _parse_uuid_safe(job_id)
    user_uuid = _parse_uuid_safe(user_id)
    if not user_uuid:
        err_state = {"job_id": job_id, "user_id": user_id, "job_type": "daily_recommendation", "status": "failed", "error_message": "Invalid user_id"}
        set_async_job_state(job_id, err_state)
        return err_state

    try:
        prev = get_async_job_state(job_id) or {}
        if prev.get("status") == "completed" and prev.get("recommendation_id"):
            return prev
        set_async_job_state(
            job_id,
            {
                **prev,
                "job_id": job_id,
                "user_id": user_id,
                "job_type": "daily_recommendation",
                "status": "processing",
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        _update_db_job(db, job_uuid, "processing")

        from app.services.recommendation_service import RecommendationService

        params = dict(request_params or {})
        raw_target_date = params.get("target_date")
        parsed_date = date.fromisoformat(raw_target_date) if isinstance(raw_target_date, str) else (raw_target_date or date.today())

        svc = RecommendationService(db)
        recs = asyncio.run(
            svc.generate_recommendations(
                user_id=user_uuid,
                calendar_event_id=_parse_uuid_safe(params.get("calendar_event_id")),
                recommendation_mode=params.get("recommendation_mode") or "general",
                occasion=params.get("occasion"),
                custom_occasion=params.get("custom_occasion"),
                target_date=parsed_date,
                target_time=params.get("target_time"),
                location_context=params.get("location_context"),
                dress_code=params.get("dress_code"),
                weather_preference=params.get("weather_preference") or "automatic",
                additional_context=params.get("additional_context"),
                excluded_item_ids=[UUID(str(x)) for x in (params.get("excluded_item_ids") or []) if _parse_uuid_safe(x)],
                preferred_item_ids=[UUID(str(x)) for x in (params.get("preferred_item_ids") or []) if _parse_uuid_safe(x)],
                outfit_preference=params.get("outfit_preference"),
                formality=params.get("formality"),
                preferred_colors=params.get("preferred_colors"),
                avoided_colors=params.get("avoided_colors"),
                specific_clothing_id=_parse_uuid_safe(params.get("specific_clothing_id")),
                limit=int(params.get("limit") or 1),
                city=params.get("city") or "New York",
                latitude=params.get("latitude"),
                longitude=params.get("longitude"),
                force_regenerate=bool(params.get("force_regenerate", False)),
                include_luxury=bool(params.get("include_luxury", False)),
                attendee_role=params.get("attendee_role") or "guest",
                wardrobe_group=params.get("wardrobe_group"),
                mark_shown_on_create=False,
            )
        )

        primary = recs[0] if recs else None
        primary_status = getattr(primary, "status", "active") if primary else "no_items"
        result_meta = {
            "recommendation_id": str(primary.id) if primary else None,
            "occasion": getattr(primary, "occasion", None) or params.get("occasion") or "Everyday",
            "target_date": parsed_date.isoformat(),
            "calendar_event_id": params.get("calendar_event_id"),
            "status": primary_status,
            "is_reused": bool(getattr(primary, "is_reused", False)) if primary else False,
            "reused_reason": getattr(primary, "reused_reason", None) if primary else None,
            "empty_reason": getattr(primary, "empty_reason", None) if primary and primary_status == "no_items" else None,
            "reasons": list(getattr(primary, "reasons", None) or getattr(primary, "_custom_reasons", None) or []) if primary and primary_status == "no_items" else None,
            "duration_seconds": round(time.time() - t0, 3),
        }
        done_state = {
            **prev,
            "job_id": job_id,
            "user_id": user_id,
            "job_type": "daily_recommendation",
            "status": "completed",
            "result": result_meta,
            "error_message": None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        set_async_job_state(job_id, done_state)
        _update_db_job(db, job_uuid, "completed", result=result_meta)
        logger.info(
            "[RecTrace:Completed] job_id=%s user_id=%s status=%s rec_id=%s total_ms=%.2f",
            job_id,
            user_id,
            primary_status,
            result_meta["recommendation_id"],
            (time.time() - t0) * 1000.0,
        )
        return result_meta

    except Exception as exc:
        try:
            db.rollback()
        except Exception:
            pass
        logger.exception(f"[RecJobs:Failed] daily recommendation job_id={job_id}: {exc}")
        err_state = {
            "job_id": job_id,
            "user_id": user_id,
            "job_type": "daily_recommendation",
            "status": "failed",
            "error_message": str(exc),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        set_async_job_state(job_id, err_state)
        _update_db_job(db, job_uuid, "failed", error=str(exc))
        raise
    finally:
        if should_close:
            db.close()


def process_weekly_plan_job(
    job_id: str,
    user_id: str,
    week_start_date: Optional[str] = None,
    force_regenerate: bool = False,
    db: Optional[Any] = None,
) -> Dict[str, Any]:
    """RQ worker task that computes and saves a 7-day weekly cloth plan asynchronously."""
    t0 = time.time()
    should_close = False
    if db is None:
        db = SessionLocal()
        should_close = True

    job_uuid = _parse_uuid_safe(job_id)
    user_uuid = _parse_uuid_safe(user_id)
    if not user_uuid:
        err_state = {"job_id": job_id, "user_id": user_id, "job_type": "weekly_plan", "status": "failed", "error_message": "Invalid user_id"}
        set_async_job_state(job_id, err_state)
        return err_state

    try:
        prev = get_async_job_state(job_id) or {}
        if prev.get("status") == "completed" and prev.get("recommendation_id"):
            return prev
        set_async_job_state(
            job_id,
            {
                **prev,
                "job_id": job_id,
                "user_id": user_id,
                "job_type": "weekly_plan",
                "status": "processing",
                "updated_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        _update_db_job(db, job_uuid, "processing")

        from app.services.weekly_planner_service import WeeklyPlannerService

        parsed_start = date.fromisoformat(week_start_date) if isinstance(week_start_date, str) and week_start_date else None
        planner = WeeklyPlannerService(db)
        plan = asyncio.run(
            planner.generate_weekly_plan(
                user_id=user_uuid,
                week_start_date=parsed_start,
                force_regenerate=force_regenerate,
                job_id=job_id,
            )
        )

        planned_days_count = sum(1 for d in (plan.days or []) if getattr(d, "outfit_id", None) is not None)
        gap_days_count = sum(1 for d in (plan.days or []) if getattr(d, "status", None) == "needs_manual_selection")
        result_meta = {
            "plan_id": str(plan.id),
            "week_start_date": plan.week_start_date.isoformat(),
            "days_count": len(plan.days or []),
            "planned_days_count": planned_days_count,
            "wardrobe_gap_days_count": gap_days_count,
            "duration_seconds": round(time.time() - t0, 3),
        }
        done_state = {
            **prev,
            "job_id": job_id,
            "user_id": user_id,
            "job_type": "weekly_plan",
            "status": "completed",
            "result": result_meta,
            "error_message": None,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        set_async_job_state(job_id, done_state)
        _update_db_job(db, job_uuid, "completed", result=result_meta)
        logger.info(f"[RecJobs:WeeklyCompleted] job_id={job_id} plan_id={plan.id} in {result_meta['duration_seconds']}s")
        return result_meta

    except Exception as exc:
        logger.exception(f"[RecJobs:Failed] weekly plan job_id={job_id}: {exc}")
        err_state = {
            "job_id": job_id,
            "user_id": user_id,
            "job_type": "weekly_plan",
            "status": "failed",
            "error_message": str(exc),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        set_async_job_state(job_id, err_state)
        _update_db_job(db, job_uuid, "failed", error=str(exc))
        raise
    finally:
        if should_close:
            db.close()
