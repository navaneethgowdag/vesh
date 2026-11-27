"""End-to-end verification tests for Weekly Outfit Generation, Persistence, Timestamps, and Job Retrieval."""

import asyncio
import importlib.util
import logging
import time
import uuid
import warnings
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SAWarning
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_user, get_db
from app.core.database import Base
from app.jobs.recommendation_jobs import (
    _IN_MEMORY_ASYNC_JOBS,
    process_daily_recommendation_job,
    process_weekly_plan_job,
)
from app.main import app
from app.models.background_job import BackgroundJob
from app.models.calendar_event import CalendarEvent
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.google_calendar_connection import GoogleCalendarConnection
from app.models.outfit import Outfit
from app.models.user import User
from app.models.user_preference import UserPreference
from app.models.weekly_plan import WeeklyPlan, WeeklyPlanDay
from app.schemas.outfit import OutfitResponse
from app.schemas.weekly_plan import WeeklyPlanResponse
from app.services.job_service import _WORKER_CHECK_CACHE, JobService
from app.services.recommendation_service import RecommendationService
from app.services.weather_service import weather_service
from app.services.weekly_planner_service import WeeklyPlannerService


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    _IN_MEMORY_ASYNC_JOBS.clear()
    _WORKER_CHECK_CACHE.clear()
    try:
        with patch("app.jobs.recommendation_jobs.get_redis_client", return_value=None), \
             patch("app.core.redis.get_redis_client", return_value=None), \
             patch("app.core.redis.get_rq_redis_client", return_value=None), \
             patch("app.core.redis.get_async_redis_client", return_value=None), \
             patch("app.services.weather_service.get_async_redis_client", return_value=None):
            yield db, engine
    finally:
        app.dependency_overrides.clear()
        _IN_MEMORY_ASYNC_JOBS.clear()
        _WORKER_CHECK_CACHE.clear()
        db.close()
        engine.dispose()


def _mk_user(db, suffix: str = "tester", casual_only_routine: bool = False) -> User:
    user = User(
        id=uuid.uuid4(),
        email=f"{suffix}_{uuid.uuid4().hex[:6]}@example.com",
        username=f"{suffix}_{uuid.uuid4().hex[:6]}",
        password_hash="hashed",
        is_active=True,
    )
    db.add(user)
    db.flush()
    routine = (
        [
            {"day": d_name, "activity": "Rest", "time_range": "All Day", "dress_code": "Casual"}
            for d_name in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
        ]
        if casual_only_routine
        else [
            {"day": "Monday", "activity": "Office", "time_range": "09:00-17:00", "dress_code": "Smart Casual"},
            {"day": "Tuesday", "activity": "College", "time_range": "09:00-15:00", "dress_code": "Casual"},
            {"day": "Wednesday", "activity": "Office", "time_range": "09:00-17:00", "dress_code": "Smart Casual"},
            {"day": "Thursday", "activity": "Outing", "time_range": "18:00-22:00", "dress_code": "Casual"},
            {"day": "Friday", "activity": "Outing", "time_range": "18:00-22:00", "dress_code": "Casual"},
            {"day": "Saturday", "activity": "Rest", "time_range": "All Day", "dress_code": "Casual"},
            {"day": "Sunday", "activity": "Rest", "time_range": "All Day", "dress_code": "Casual"},
        ]
    )
    db.add(
        UserPreference(
            id=uuid.uuid4(),
            user_id=user.id,
            preferred_fits={"fits": ["regular"]},
            weekly_routine=routine,
        )
    )
    db.commit()
    db.refresh(user)
    return user


def _seed_wardrobe(db, user_id: uuid.UUID, small: bool = False):
    occs = ["office", "everyday", "casual_outing", "college", "gym"]
    items = []
    specs = (
        [
            ("Classic White Tee", "topwear", "White", 0.45),
            ("Blue Denim Jeans", "bottomwear", "Denim Blue", 0.45),
            ("White Sneakers", "footwear", "White", 0.35),
        ]
        if small
        else [
            ("Crisp White Oxford Shirt", "topwear", "White", 0.70),
            ("Sky Linen Shirt", "topwear", "Blue", 0.65),
            ("Navy Knit Polo", "topwear", "Navy", 0.55),
            ("Charcoal Overshirt", "topwear", "Grey", 0.60),
            ("Olive Crewneck Tee", "topwear", "Olive", 0.40),
            ("Tailored Charcoal Chinos", "bottomwear", "Grey", 0.72),
            ("Navy Wool Trousers", "bottomwear", "Navy", 0.78),
            ("Dark Selvedge Jeans", "bottomwear", "Denim Blue", 0.45),
            ("Beige Cotton Chinos", "bottomwear", "Beige", 0.55),
            ("Brown Leather Loafers", "footwear", "Brown", 0.72),
            ("Minimal White Sneakers", "footwear", "White", 0.38),
        ]
    )
    for name, cat, color, formality in specs:
        c = Clothing(
            id=uuid.uuid4(),
            user_id=user_id,
            name=name,
            category=cat,
            subcategory=cat,
            color=color,
            occasion="Office" if formality >= 0.65 else "Everyday",
            laundry_status="clean",
            wear_count=0,
            wear_count_since_wash=0,
            processing_status="completed",
            processing_stage="completed",
            review_required=False,
        )
        db.add(c)
        db.flush()
        db.add(
            ClothingAnalysis(
                id=uuid.uuid4(),
                clothing_id=c.id,
                occasion_tags=occs,
                feature_vector={
                    "is_finalized": True,
                    "verified_attributes": {"name": name, "formality": formality},
                },
            )
        )
        items.append(c)
    db.commit()
    return items


def _mock_weather_payload(week_start: date):
    daily_fc = {}
    for idx in range(14):
        d = (week_start + timedelta(days=idx)).isoformat()
        daily_fc[d] = {
            "temp": 22.0 + (idx % 3),
            "feels_like": 22.0 + (idx % 3),
            "high_temp": 25.0 + (idx % 3),
            "low_temp": 18.0,
            "humidity": 52,
            "weather_condition": "Partly Cloudy",
            "condition": "Partly Cloudy",
            "weather_code": 2,
            "icon": "cloud-sun",
            "rain_probability": 10,
            "uv_index": 5.0,
            "is_rainy": False,
            "is_cloudy": False,
            "is_sunny": True,
            "summary": "Mild week",
        }
    return {
        "city": "Austin",
        "country": "US",
        "temp": 23.0,
        "feels_like": 23.0,
        "humidity": 50,
        "weather_condition": "Sunny",
        "condition": "Sunny",
        "weather_code": 0,
        "icon": "sun",
        "rain_probability": 5,
        "precipitation": 0.0,
        "wind_speed": 6.0,
        "uv_index": 5.0,
        "high_temp": 26.0,
        "low_temp": 18.0,
        "is_rainy": False,
        "is_cloudy": False,
        "is_sunny": True,
        "daily_forecast": daily_fc,
    }


def _assert_no_session_warnings(recorded):
    bad = [
        str(w.message)
        for w in recorded
        if issubclass(w.category, SAWarning)
        and ("not in session" in str(w.message) or "Outfit.recommendations" in str(w.message))
    ]
    assert bad == [], f"Unexpected SQLAlchemy relationship warnings: {bad}"


def test_weekly_generate_async_completes_persists_and_returns_days_and_timestamps(db_session):
    db, _ = db_session
    user = _mk_user(db, "weekly_e2e")
    _seed_wardrobe(db, user.id)
    week_start = date(2026, 11, 23)  # Monday

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    weather_mock = AsyncMock(return_value=_mock_weather_payload(week_start))
    captured_threads = []

    def _fake_thread(target, name=None, daemon=None):
        class _ImmediateThread:
            def start(self_inner):
                # Do not run background thread before verifying HTTP 202 queued response; store target
                captured_threads.append(target)
        return _ImmediateThread()

    with patch.object(weather_service, "get_current_weather", weather_mock), \
         patch("app.services.job_service.threading.Thread", side_effect=_fake_thread), \
         patch("app.services.job_service.get_rq_redis_client", return_value=None):
        resp = client.post(
            "/api/v1/planner/weekly/generate-async",
            json={"week_start_date": week_start.isoformat(), "force_regenerate": False},
        )
        assert resp.status_code == 202
        dispatched = resp.json()
        job_id = dispatched["job_id"]
        assert dispatched["status"] in ("queued", "processing")

        # Execute the background job on the same SQLite test session cleanly
        result_meta = process_weekly_plan_job(
            job_id=job_id,
            user_id=str(user.id),
            week_start_date=week_start.isoformat(),
            force_regenerate=False,
            db=db,
        )
        assert result_meta["days_count"] == 7

        # Poll job status endpoint -> must return completed + plan + 7 days + valid Outfit timestamps
        status_resp = client.get(f"/api/v1/planner/jobs/{job_id}")
        assert status_resp.status_code == 200
        status_body = status_resp.json()
        assert status_body["status"] == "completed"
        plan_json = status_body["plan"]
        assert plan_json is not None
        assert len(plan_json["days"]) == 7
        for d in plan_json["days"]:
            assert d["outfit"] is not None
            assert d["outfit"]["created_at"] is not None
            assert d["outfit"]["updated_at"] is not None
            assert len(d["outfit"]["clothing_items"]) >= 2

        # Persisted weekly retrieval without auto_generate returns the exact same plan
        weekly_resp = client.get(f"/api/v1/planner/weekly?week_start_date={week_start.isoformat()}&auto_generate=false")
        assert weekly_resp.status_code == 200
        assert weekly_resp.json()["id"] == plan_json["id"]


def test_daily_recommendation_job_status_no_500_no_sa_warning(db_session):
    db, _ = db_session
    user = _mk_user(db, "daily_e2e")
    _seed_wardrobe(db, user.id)
    target_dt = date(2026, 11, 24)

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    weather_mock = AsyncMock(return_value=_mock_weather_payload(target_dt))
    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always", SAWarning)
        with patch.object(weather_service, "get_current_weather", weather_mock), \
             patch("app.services.job_service.threading.Thread", return_value=type("T", (), {"start": lambda self: None})()), \
             patch("app.services.job_service.get_rq_redis_client", return_value=None):
            dispatch_resp = client.post(
                "/api/v1/recommendations/generate-async",
                json={"occasion": "Office", "target_date": target_dt.isoformat(), "limit": 1},
            )
            assert dispatch_resp.status_code == 202
            job_id = dispatch_resp.json()["job_id"]

            process_daily_recommendation_job(
                job_id=job_id,
                user_id=str(user.id),
                request_params={"occasion": "Office", "target_date": target_dt.isoformat(), "limit": 1, "city": "Austin"},
                db=db,
            )

            poll_resp = client.get(f"/api/v1/recommendations/jobs/{job_id}")
            assert poll_resp.status_code == 200
            body = poll_resp.json()
            assert body["status"] == "completed"
            rec_json = body["recommendation"]
            assert rec_json is not None
            assert rec_json["outfit"] is not None
            assert rec_json["outfit"]["created_at"] is not None
            assert rec_json["outfit"]["updated_at"] is not None

    _assert_no_session_warnings(recorded)


def test_get_active_recommendation_respects_weekly_plan_without_sa_warning(db_session):
    db, _ = db_session
    user = _mk_user(db, "active_rec")
    _seed_wardrobe(db, user.id)
    week_start = date(2026, 11, 23)

    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always", SAWarning)
        with patch.object(weather_service, "get_current_weather", AsyncMock(return_value=_mock_weather_payload(week_start))):
            planner = WeeklyPlannerService(db)
            asyncio.run(planner.generate_weekly_plan(user_id=user.id, week_start_date=week_start))

        rec_svc = RecommendationService(db)
        # 1) Weekly plan hydration path (0b)
        active_from_plan = rec_svc.get_active_recommendation(
            user_id=user.id,
            occasion="Office",
            target_date=week_start,
        )
        assert active_from_plan is not None
        assert active_from_plan.outfit is not None
        assert active_from_plan.outfit.created_at is not None
        assert OutfitResponse.model_validate(active_from_plan.outfit)

        # 2) Daily recommendation fallback path when weekly plan does not match target_date
        future_date = date(2026, 12, 10)
        with patch.object(weather_service, "get_current_weather", AsyncMock(return_value=_mock_weather_payload(future_date))):
            recs = asyncio.run(
                rec_svc.generate_recommendations(user_id=user.id, occasion="Office", target_date=future_date, limit=1)
            )
            assert len(recs) == 1
        active_daily = rec_svc.get_active_recommendation(user_id=user.id, occasion=recs[0].occasion, target_date=future_date)
        assert active_daily is not None
        assert OutfitResponse.model_validate(active_daily.outfit)

    _assert_no_session_warnings(recorded)


def test_outfit_response_handles_legacy_null_timestamps(db_session):
    db, _ = db_session
    user = _mk_user(db, "legacy_null")
    items = _seed_wardrobe(db, user.id, small=True)
    week_start = date(2026, 11, 23)

    # Simulate legacy DB outfit row where created_at and updated_at were NULL
    legacy_outfit = Outfit(
        id=uuid.uuid4(),
        user_id=user.id,
        name="Legacy Outfit",
        occasion="Office",
        season="All-Season",
    )
    legacy_outfit.created_at = None
    legacy_outfit.updated_at = None
    legacy_outfit.clothing_items = items[:2]

    validated_outfit = OutfitResponse.model_validate(legacy_outfit)
    assert validated_outfit.id == legacy_outfit.id
    assert validated_outfit.created_at is None

    # Validate inside a full WeeklyPlanResponse as well
    plan_id = uuid.uuid4()
    plan = WeeklyPlan(
        id=plan_id,
        user_id=user.id,
        week_start_date=week_start,
        week_end_date=week_start + timedelta(days=6),
        status="active",
        days=[
            WeeklyPlanDay(
                id=uuid.uuid4(),
                weekly_plan_id=plan_id,
                plan_date=week_start,
                outfit_id=legacy_outfit.id,
                outfit=legacy_outfit,
                status="planned",
            )
        ],
    )
    validated_plan = WeeklyPlanResponse.model_validate(plan)
    assert validated_plan.days[0].outfit is not None
    assert validated_plan.days[0].outfit.name == "Legacy Outfit"


def test_alembic_migration_backfills_null_outfit_timestamps_and_sets_defaults():
    migration_path = (
        Path(__file__).resolve().parent.parent
        / "alembic"
        / "versions"
        / "u0k8714n5l3h_ensure_outfit_timestamps_default_and_backfill.py"
    )
    assert migration_path.exists()
    spec = importlib.util.spec_from_file_location("u0k8714n5l3h_mig", str(migration_path))
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    assert mig.revision == "u0k8714n5l3h"
    assert mig.down_revision == "t9j7603m4k2g"

    eng = create_engine("sqlite:///:memory:")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE outfits (id TEXT PRIMARY KEY, created_at DATETIME, updated_at DATETIME)"))
        conn.execute(text("INSERT INTO outfits (id, created_at, updated_at) VALUES ('o1', NULL, NULL)"))
        conn.execute(text("INSERT INTO outfits (id, created_at, updated_at) VALUES ('o2', '2026-01-01 00:00:00', NULL)"))

        class _FakeOp:
            @staticmethod
            def get_bind():
                return conn

            @staticmethod
            def execute(stmt):
                return conn.execute(stmt)

            @staticmethod
            def alter_column(*args, **kwargs):
                pass

        original_op = mig.op
        mig.op = _FakeOp
        try:
            mig.upgrade()
            rows = conn.execute(text("SELECT id, created_at, updated_at FROM outfits ORDER BY id")).fetchall()
            for r in rows:
                assert r[1] is not None
                assert r[2] is not None
            mig.downgrade()
        finally:
            mig.op = original_op
    eng.dispose()


def test_weekly_planner_regeneration_atomic_rollback_preserves_prior_plan(db_session):
    db, _ = db_session
    user = _mk_user(db, "rollback_test")
    _seed_wardrobe(db, user.id)
    week_start = date(2026, 11, 23)

    with patch.object(weather_service, "get_current_weather", AsyncMock(return_value=_mock_weather_payload(week_start))):
        planner = WeeklyPlannerService(db)
        initial = asyncio.run(planner.generate_weekly_plan(user_id=user.id, week_start_date=week_start))
        assert len(initial.days) == 7
        mon_outfit_before = initial.days[0].outfit_id
        tue_outfit_before = initial.days[1].outfit_id

        # Simulate DB commit failure in save_plan during forced regeneration
        with patch.object(planner.repo, "save_plan", side_effect=RuntimeError("Simulated DB commit failure")):
            with pytest.raises(RuntimeError, match="Simulated DB commit failure"):
                asyncio.run(planner.generate_weekly_plan(user_id=user.id, week_start_date=week_start, force_regenerate=True))

        # Expire session cache and verify previous committed plan is 100% intact
        db.expire_all()
        reloaded = planner.get_plan(user.id, week_start)
        assert reloaded is not None
        assert len(reloaded.days) == 7
        assert reloaded.days[0].outfit_id == mon_outfit_before
        assert reloaded.days[1].outfit_id == tue_outfit_before


def test_weekly_planner_regeneration_preserves_accepted_and_worn_days_and_updates_in_place(db_session):
    db, _ = db_session
    user = _mk_user(db, "preserve_days")
    _seed_wardrobe(db, user.id)
    week_start = date(2026, 11, 23)

    with patch.object(weather_service, "get_current_weather", AsyncMock(return_value=_mock_weather_payload(week_start))):
        planner = WeeklyPlannerService(db)
        initial = asyncio.run(planner.generate_weekly_plan(user_id=user.id, week_start_date=week_start))
        plan_id = initial.id
        mon_day = next(d for d in initial.days if d.plan_date == week_start)
        tue_day = next(d for d in initial.days if d.plan_date == week_start + timedelta(days=1))
        mon_outfit_id = mon_day.outfit_id
        tue_outfit_id = tue_day.outfit_id

        planner.update_day_status(user.id, plan_id, mon_day.id, "accepted")
        planner.update_day_status(user.id, plan_id, tue_day.id, "worn")

        regenerated = asyncio.run(
            planner.generate_weekly_plan(user_id=user.id, week_start_date=week_start, force_regenerate=True)
        )
        assert regenerated.id == plan_id
        assert db.query(WeeklyPlan).filter(WeeklyPlan.user_id == user.id).count() == 1
        assert len(regenerated.days) == 7

        mon_after = next(d for d in regenerated.days if d.plan_date == week_start)
        tue_after = next(d for d in regenerated.days if d.plan_date == week_start + timedelta(days=1))
        assert mon_after.status == "accepted" and mon_after.outfit_id == mon_outfit_id
        assert tue_after.status == "worn" and tue_after.outfit_id == tue_outfit_id


def test_weekly_planner_batches_weather_and_calendar_once_and_logs_trace(db_session, caplog):
    db, _ = db_session
    user = _mk_user(db, "batch_trace")
    _seed_wardrobe(db, user.id)
    week_start = date(2026, 11, 23)

    db.add(GoogleCalendarConnection(user_id=user.id, google_email="a@b.com", is_connected=True))
    db.add(
        CalendarEvent(
            id=uuid.uuid4(),
            user_id=user.id,
            event_date=week_start + timedelta(days=2),
            title="Board Meeting",
            occasion="Business Meeting",
            event_type="business_meeting",
            event_source="google_calendar",
            status="scheduled",
        )
    )
    db.commit()

    weather_spy = AsyncMock(return_value=_mock_weather_payload(week_start))
    caplog.set_level(logging.INFO, logger="app.services.weekly_planner_service")

    t0 = time.perf_counter()
    with patch.object(weather_service, "get_current_weather", weather_spy), \
         patch("app.services.calendar_sentiment_service.CalendarSentimentService.analyze_day_events", return_value={
             "has_calendar_plan": True,
             "occasion": "Business Meeting",
             "sentiment": "focused",
             "mood": "focused",
             "dress_code": "formal",
             "formality": 0.85,
             "rationale": "Board presentation",
             "provider": "mock_groq",
         }):
        planner = WeeklyPlannerService(db)
        plan = asyncio.run(
            planner.generate_weekly_plan(user_id=user.id, week_start_date=week_start, job_id="trace-job-1")
        )
    elapsed = time.perf_counter() - t0

    assert len(plan.days) == 7
    assert weather_spy.await_count == 1  # Single weather call for all 7 days!
    assert elapsed < 3.0  # Fast local execution (<3s vs 75s prior)
    trace_logs = [rec.message for rec in caplog.records if "[WeeklyTrace]" in rec.message]
    assert any(
        "job_id=trace-job-1" in msg and "db_load_ms=" in msg and "weather_ms=" in msg and "persist_ms=" in msg and "total_ms=" in msg
        for msg in trace_logs
    )


def test_planner_and_recommendation_jobs_cross_user_isolation_and_error_safety(db_session):
    db, _ = db_session
    user_a = _mk_user(db, "user_a")
    user_b = _mk_user(db, "user_b")

    job_id = str(uuid.uuid4())
    db.add(
        BackgroundJob(
            id=uuid.UUID(job_id),
            user_id=user_a.id,
            job_type="weekly_plan",
            status="failed",
            payload_ref={"week_start_date": "2026-11-23"},
            error_message="Internal generation failure",
        )
    )
    db.commit()

    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)

    # User B cannot access User A's job (strict 403 on both planner and recommendations job status endpoints)
    app.dependency_overrides[get_current_user] = lambda: user_b
    assert client.get(f"/api/v1/planner/jobs/{job_id}").status_code == 403
    assert client.get(f"/api/v1/recommendations/jobs/{job_id}").status_code == 403

    # User A gets clean failed status payload (no 500!)
    app.dependency_overrides[get_current_user] = lambda: user_a
    r_plan = client.get(f"/api/v1/planner/jobs/{job_id}")
    assert r_plan.status_code == 200
    assert r_plan.json()["status"] == "failed"
    assert r_plan.json()["error_message"] == "Internal generation failure"

    # Unknown UUID returns clean 404 (not 500)
    assert client.get(f"/api/v1/planner/jobs/{uuid.uuid4()}").status_code == 404
    assert client.get(f"/api/v1/recommendations/jobs/{uuid.uuid4()}").status_code == 404


def test_weekly_job_deduplication_and_stale_recovery(db_session):
    db, _ = db_session
    user = _mk_user(db, "dedup_user")

    with patch("app.services.job_service.threading.Thread", return_value=type("T", (), {"start": lambda self: None})()), \
         patch("app.services.job_service.get_rq_redis_client", return_value=None):
        j1 = JobService(db).enqueue_weekly_plan_job(user_id=user.id, week_start_date="2026-11-23", force_regenerate=False)
        # Clear in-memory worker cache to simulate another web worker or server refresh
        _WORKER_CHECK_CACHE.clear()
        j2 = JobService(db).enqueue_weekly_plan_job(user_id=user.id, week_start_date="2026-11-23", force_regenerate=False)
        assert j2["job_id"] == j1["job_id"]

    # Stale worker recovery (>180s stuck in processing)
    stale_row = db.query(BackgroundJob).filter(BackgroundJob.id == uuid.UUID(j1["job_id"])).first()
    stale_row.status = "processing"
    stale_row.updated_at = datetime.now(timezone.utc) - timedelta(seconds=250)
    stale_row.created_at = datetime.now(timezone.utc) - timedelta(seconds=250)
    db.commit()
    _IN_MEMORY_ASYNC_JOBS.pop(j1["job_id"], None)

    recovered = JobService(db).get_async_recommendation_job(j1["job_id"], user.id)
    assert recovered["status"] == "failed"
    assert "180 seconds" in (recovered.get("error_message") or "")


def test_weekly_planner_small_and_insufficient_wardrobe_graceful_handling(db_session):
    db, _ = db_session
    week_start = date(2026, 11, 23)

    # Case 1: Empty / <2 items wardrobe
    user_empty = _mk_user(db, "empty_wardrobe")
    with patch.object(weather_service, "get_current_weather", AsyncMock(return_value=_mock_weather_payload(week_start))):
        planner = WeeklyPlannerService(db)
        plan_empty = asyncio.run(planner.generate_weekly_plan(user_id=user_empty.id, week_start_date=week_start))
        assert len(plan_empty.days) == 7
        assert all(d.status == "needs_manual_selection" and d.outfit_id is None for d in plan_empty.days)

    # Case 2: Small capsule (1 top, 1 bottom, 1 shoe) reuses cleanly without failing
    user_small = _mk_user(db, "small_wardrobe", casual_only_routine=True)
    _seed_wardrobe(db, user_small.id, small=True)
    with patch.object(weather_service, "get_current_weather", AsyncMock(return_value=_mock_weather_payload(week_start))):
        plan_small = asyncio.run(planner.generate_weekly_plan(user_id=user_small.id, week_start_date=week_start))
        assert len(plan_small.days) == 7
        assert all(d.outfit_id is not None and d.outfit is not None for d in plan_small.days)
