"""Automated tests for 7-day history-aware recommendations, persistence, wear counts, and wardrobe loading."""

import asyncio
import importlib.util
import time
import uuid
import warnings
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import OperationalError, SAWarning
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_current_user, get_db
from app.core.database import Base
from app.core.security import create_access_token
from app.jobs.recommendation_jobs import _IN_MEMORY_ASYNC_JOBS, process_daily_recommendation_job
from app.main import app
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.outfit import Outfit
from app.models.recommendation import Recommendation
from app.models.recommendation_feedback import RecommendationFeedback
from app.models.user import User
from app.models.user_preference import UserPreference
from app.repositories.wardrobe_repository import WardrobeRepository
from app.services.job_service import _WORKER_CHECK_CACHE
from app.services.recommendation_service import RecommendationService
from app.services.rotation_policy_service import compute_outfit_fingerprint
from app.services.weather_service import weather_service


@pytest.fixture
def db_ctx():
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
            yield db, engine, SessionLocal
    finally:
        app.dependency_overrides.clear()
        _IN_MEMORY_ASYNC_JOBS.clear()
        _WORKER_CHECK_CACHE.clear()
        db.close()
        engine.dispose()


def _mk_user(db, suffix: str = "u") -> User:
    user = User(
        id=uuid.uuid4(),
        email=f"{suffix}_{uuid.uuid4().hex[:6]}@example.com",
        username=f"{suffix}_{uuid.uuid4().hex[:6]}",
        password_hash="x",
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(
        UserPreference(
            id=uuid.uuid4(),
            user_id=user.id,
            preferred_fits={"fits": ["regular"], "comfort_priority": "comfort"},
        )
    )
    db.commit()
    db.refresh(user)
    return user


def _add_garment(
    db,
    user_id: uuid.UUID,
    name: str,
    category: str,
    color: str = "Navy",
    occasion: str = "Everyday",
    formality: float = 0.45,
    laundry_status: str = "clean",
    fit: str = "Regular",
    material: str = "Cotton",
    processing_status: str = "completed",
    is_finalized: bool = True,
    review_required: bool = False,
) -> Clothing:
    c = Clothing(
        id=uuid.uuid4(),
        user_id=user_id,
        name=name,
        category=category,
        subcategory=category,
        color=color,
        occasion=occasion,
        fit=fit,
        material=material,
        wear_count=0,
        processing_status=processing_status,
        processing_stage="completed" if is_finalized else processing_status,
        review_required=review_required,
        is_finalized=is_finalized,
    )
    c.laundry_status = laundry_status
    db.add(c)
    db.flush()
    if c.analysis:
        c.analysis.occasion_tags = ["everyday", "office", "casual_outing"]
        fv = dict(c.analysis.feature_vector or {})
        fv.update({
            "is_finalized": is_finalized,
            "processing_status": processing_status,
            "processing_stage": "completed" if is_finalized else processing_status,
            "review_required": review_required,
            "verified_attributes": {"name": name, "formality": formality},
        })
        c.analysis.feature_vector = fv
    else:
        db.add(
            ClothingAnalysis(
                id=uuid.uuid4(),
                clothing_id=c.id,
                occasion_tags=["everyday", "office", "casual_outing"],
                feature_vector={
                    "is_finalized": is_finalized,
                    "processing_status": processing_status,
                    "processing_stage": "completed" if is_finalized else processing_status,
                    "review_required": review_required,
                    "verified_attributes": {"name": name, "formality": formality},
                },
            )
        )
    db.commit()
    db.refresh(c)
    return c


def _mock_weather(temp: float = 22.0, condition: str = "Sunny"):
    return AsyncMock(
        return_value={
            "city": "Austin",
            "country": "US",
            "temp": temp,
            "feels_like": temp,
            "humidity": 50,
            "weather_condition": condition,
            "condition": condition,
            "weather_code": 0,
            "icon": "sun",
            "rain_probability": 5,
            "precipitation": 0.0,
            "wind_speed": 5.0,
            "uv_index": 5.0,
            "high_temp": temp + 3,
            "low_temp": temp - 4,
            "is_rainy": False,
            "is_cloudy": False,
            "is_sunny": True,
        }
    )


def test_01_exact_same_outfit_not_recommended_twice_within_7_days(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t01")
    _add_garment(db, user.id, "White Tee", "topwear", "White")
    _add_garment(db, user.id, "Blue Oxford Shirt", "topwear", "Blue")
    _add_garment(db, user.id, "Navy Chinos", "bottomwear", "Navy")
    _add_garment(db, user.id, "Beige Trousers", "bottomwear", "Beige")
    _add_garment(db, user.id, "White Sneakers", "footwear", "White")

    svc = RecommendationService(db)
    target_dt = date(2026, 11, 27)
    seen_fps = []

    with patch.object(weather_service, "get_current_weather", _mock_weather()):
        for step in range(4):
            recs = asyncio.run(
                svc.generate_recommendations(
                    user_id=user.id,
                    occasion="Everyday",
                    target_date=target_dt,
                    force_regenerate=(step > 0),
                    limit=1,
                )
            )
            assert len(recs) == 1
            assert recs[0].outfit is not None
            fp = compute_outfit_fingerprint(recs[0].outfit.clothing_items)
            assert fp not in seen_fps, f"Repeated outfit fingerprint within 7 days on step {step}: {fp}"
            seen_fps.append(fp)


def test_02_recently_recommended_individual_items_deprioritized_and_fresh_prioritized(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t02")
    t1 = _add_garment(db, user.id, "Navy Shirt", "topwear", "Navy")
    t2 = _add_garment(db, user.id, "Olive Shirt", "topwear", "Olive")
    b1 = _add_garment(db, user.id, "Charcoal Pants", "bottomwear", "Grey")
    b2 = _add_garment(db, user.id, "Khaki Chinos", "bottomwear", "Beige")
    s1 = _add_garment(db, user.id, "White Sneakers", "footwear", "White")

    # Prior shown recommendation from 2 days ago used t1 + b1
    old_outfit = Outfit(id=uuid.uuid4(), user_id=user.id, name="Past Look", occasion="Everyday", season="All-Season")
    old_outfit.clothing_items = [t1, b1, s1]
    db.add(old_outfit)
    db.flush()
    db.add(
        Recommendation(
            id=uuid.uuid4(),
            user_id=user.id,
            outfit_id=old_outfit.id,
            occasion="Everyday",
            shown_to_user=True,
            outfit_fingerprint=compute_outfit_fingerprint([t1, b1, s1]),
            item_ids=[str(t1.id), str(b1.id), str(s1.id)],
            created_at=datetime.now(timezone.utc) - timedelta(days=2),
        )
    )
    db.commit()

    svc = RecommendationService(db)
    with patch.object(weather_service, "get_current_weather", _mock_weather()):
        recs = asyncio.run(
            svc.generate_recommendations(user_id=user.id, occasion="Everyday", force_regenerate=True, limit=1)
        )
    assert len(recs) == 1
    chosen_ids = {i.id for i in recs[0].outfit.clothing_items}
    assert t2.id in chosen_ids and b2.id in chosen_ids


def test_03_older_recommendations_outside_7_day_window_not_excluded(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t03")
    t1 = _add_garment(db, user.id, "Only Shirt", "topwear", "White")
    b1 = _add_garment(db, user.id, "Only Chinos", "bottomwear", "Navy")
    s1 = _add_garment(db, user.id, "Only Shoes", "footwear", "Brown")

    # Recommendation from 10 days ago (outside 7-day window)
    old_outfit = Outfit(id=uuid.uuid4(), user_id=user.id, name="10d Old", occasion="Everyday", season="All-Season")
    old_outfit.clothing_items = [t1, b1, s1]
    db.add(old_outfit)
    db.flush()
    db.add(
        Recommendation(
            id=uuid.uuid4(),
            user_id=user.id,
            outfit_id=old_outfit.id,
            occasion="Everyday",
            shown_to_user=True,
            outfit_fingerprint=compute_outfit_fingerprint([t1, b1, s1]),
            item_ids=[str(t1.id), str(b1.id), str(s1.id)],
            created_at=datetime.now(timezone.utc) - timedelta(days=10),
        )
    )
    db.commit()

    svc = RecommendationService(db)
    with patch.object(weather_service, "get_current_weather", _mock_weather()):
        recs = asyncio.run(
            svc.generate_recommendations(user_id=user.id, occasion="Everyday", force_regenerate=True, limit=1)
        )
    assert len(recs) == 1
    assert recs[0].status == "active"
    assert recs[0].is_reused is False


def test_04_small_wardrobe_reuses_items_gracefully_with_honest_status(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t04")
    t1 = _add_garment(db, user.id, "White Tee", "topwear", "White")
    t2 = _add_garment(db, user.id, "Navy Tee", "topwear", "Navy")
    b1 = _add_garment(db, user.id, "Jeans", "bottomwear", "Denim Blue")
    s1 = _add_garment(db, user.id, "Sneakers", "footwear", "White")

    # Previously recommended t1 + b1 (b1 must be reused because there is only 1 bottom)
    old_outfit = Outfit(id=uuid.uuid4(), user_id=user.id, name="Day 1", occasion="Everyday", season="All-Season")
    old_outfit.clothing_items = [t1, b1, s1]
    db.add(old_outfit)
    db.flush()
    db.add(
        Recommendation(
            id=uuid.uuid4(),
            user_id=user.id,
            outfit_id=old_outfit.id,
            occasion="Everyday",
            shown_to_user=True,
            outfit_fingerprint=compute_outfit_fingerprint([t1, b1, s1]),
            item_ids=[str(t1.id), str(b1.id), str(s1.id)],
            created_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
    )
    db.commit()

    svc = RecommendationService(db)
    with patch.object(weather_service, "get_current_weather", _mock_weather()):
        recs = asyncio.run(
            svc.generate_recommendations(user_id=user.id, occasion="Everyday", force_regenerate=True, limit=1)
        )
    assert len(recs) == 1
    chosen_ids = {i.id for i in recs[0].outfit.clothing_items}
    assert t2.id in chosen_ids and b1.id in chosen_ids
    assert recs[0].status == "active"  # main combo (t2 + b1) is new even though b1 was reused!


def test_05_exhausted_and_empty_wardrobe_return_exact_explanatory_messages(db_ctx):
    db, _, _ = db_ctx
    # Case A: Exhausted small wardrobe (only 1 complete outfit, already shown within 7 days)
    user_ex = _mk_user(db, "t05_ex")
    t1 = _add_garment(db, user_ex.id, "Solo Shirt", "topwear", "White")
    b1 = _add_garment(db, user_ex.id, "Solo Jeans", "bottomwear", "Denim Blue")
    s1 = _add_garment(db, user_ex.id, "Solo Shoes", "footwear", "White")

    svc = RecommendationService(db)
    with patch.object(weather_service, "get_current_weather", _mock_weather()):
        r1 = asyncio.run(svc.generate_recommendations(user_id=user_ex.id, occasion="Everyday", limit=1))
        assert r1[0].status == "active"

        r2 = asyncio.run(
            svc.generate_recommendations(user_id=user_ex.id, occasion="Everyday", force_regenerate=True, limit=1)
        )
        assert r2[0].status == "no_fresh_combinations"
        assert r2[0].is_reused is True
        assert r2[0].fresh_alternatives_available is False
        assert "No more fresh outfit combinations are available" in (r2[0].reused_reason or "")
        assert {i.id for i in r2[0].outfit.clothing_items} == {t1.id, b1.id, s1.id}

    # Case B: Completely empty wardrobe
    user_empty = _mk_user(db, "t05_empty")
    with patch.object(weather_service, "get_current_weather", _mock_weather()):
        r_empty = asyncio.run(svc.generate_recommendations(user_id=user_empty.id, occasion="Everyday", limit=1))
        assert r_empty[0].status == "no_items"
        assert r_empty[0].can_wear is False
        assert "No suitable outfit is currently available from your wardrobe" in r_empty[0].empty_reason["message"]


def test_06_laundry_ineligible_items_excluded(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t06")
    clean_top = _add_garment(db, user.id, "Clean Tee", "topwear", "White", laundry_status="clean")
    dirty_top = _add_garment(db, user.id, "Dirty Tee", "topwear", "Black", laundry_status="in_laundry")
    _add_garment(db, user.id, "Chinos", "bottomwear", "Navy", laundry_status="clean")
    _add_garment(db, user.id, "Sneakers", "footwear", "White", laundry_status="clean")

    svc = RecommendationService(db)
    with patch.object(weather_service, "get_current_weather", _mock_weather()):
        recs = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", limit=1))
    ids = {i.id for i in recs[0].outfit.clothing_items}
    assert clean_top.id in ids and dirty_top.id not in ids


def test_07_weather_and_occasion_constraints_preserved(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t07")
    shirt = _add_garment(db, user.id, "Formal White Dress Shirt", "topwear", "White", occasion="Office", formality=0.80)
    trousers = _add_garment(db, user.id, "Tailored Charcoal Trousers", "bottomwear", "Grey", occasion="Office", formality=0.85)
    shoes = _add_garment(db, user.id, "Brown Oxford Shoes", "footwear", "Brown", occasion="Office", formality=0.85)
    # Gym tee should NOT beat formal shirt for Office
    _add_garment(db, user.id, "Gym Tank Top", "topwear", "Red", occasion="Gym", formality=0.15)

    svc = RecommendationService(db)
    with patch.object(weather_service, "get_current_weather", _mock_weather(temp=19.0, condition="Clear")):
        recs = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Office", limit=1))
    assert recs[0].status == "active"
    ids = {i.id for i in recs[0].outfit.clothing_items}
    assert shirt.id in ids and trousers.id in ids and shoes.id in ids
    assert recs[0].temperature == 19.0


def test_08_recommendation_generation_does_not_increment_wear_counts_and_single_wear_increments_once(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t08")
    t1 = _add_garment(db, user.id, "Shirt", "topwear", "White")
    b1 = _add_garment(db, user.id, "Chinos", "bottomwear", "Navy")
    s1 = _add_garment(db, user.id, "Loafers", "footwear", "Brown")

    svc = RecommendationService(db)
    with patch.object(weather_service, "get_current_weather", _mock_weather()):
        recs = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", limit=1))

    db.refresh(t1); db.refresh(b1); db.refresh(s1)
    assert t1.wear_count == 0 and b1.wear_count == 0 and s1.wear_count == 0

    # Confirming actual wear must increment wear_count by +1 (NOT +2)
    res = svc.mark_outfit_as_worn(user_id=user.id, outfit_id=recs[0].outfit.id, recommendation_id=recs[0].id)
    assert res["success"] is True
    db.refresh(t1); db.refresh(b1); db.refresh(s1)
    assert t1.wear_count == 1 and b1.wear_count == 1 and s1.wear_count == 1


def test_09_history_persisted_retrieved_after_restart_and_unviewed_or_no_feedback_handled_correctly(db_ctx):
    db, _, SessionLocal = db_ctx
    user = _mk_user(db, "t09")
    t1 = _add_garment(db, user.id, "White Tee", "topwear", "White")
    t2 = _add_garment(db, user.id, "Blue Shirt", "topwear", "Blue")
    b1 = _add_garment(db, user.id, "Navy Chinos", "bottomwear", "Navy")
    s1 = _add_garment(db, user.id, "Sneakers", "footwear", "White")

    # Insert an UNVIEWED recommendation with t1 + b1 -> must NOT be assumed worn or rejected
    unviewed_outfit = Outfit(id=uuid.uuid4(), user_id=user.id, name="Unviewed", occasion="Everyday", season="All-Season")
    unviewed_outfit.clothing_items = [t1, b1, s1]
    db.add(unviewed_outfit)
    db.flush()
    db.add(
        Recommendation(
            id=uuid.uuid4(),
            user_id=user.id,
            outfit_id=unviewed_outfit.id,
            occasion="Everyday",
            shown_to_user=False,
            outfit_fingerprint=compute_outfit_fingerprint([t1, b1, s1]),
            item_ids=[str(t1.id), str(b1.id), str(s1.id)],
            created_at=datetime.now(timezone.utc) - timedelta(hours=3),
        )
    )
    db.commit()

    # Fresh session (simulates backend restart / new worker session)
    db2 = SessionLocal()
    try:
        svc2 = RecommendationService(db2)
        hist = svc2.rec_repo.get_recent_history_window(user.id, window_days=7)
        assert len(hist) == 1
        assert hist[0].shown_to_user is False

        # Absent feedback & unviewed must still generate normally
        with patch.object(weather_service, "get_current_weather", _mock_weather()):
            recs = asyncio.run(svc2.generate_recommendations(user_id=user.id, occasion="Everyday", limit=1))
        assert recs[0].status == "active"
        assert recs[0].shown_to_user is True
    finally:
        db2.close()


def test_10_recommendation_relationships_saved_without_sa_warnings(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t10")
    _add_garment(db, user.id, "Shirt", "topwear", "White")
    _add_garment(db, user.id, "Pants", "bottomwear", "Black")
    _add_garment(db, user.id, "Shoes", "footwear", "Brown")

    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always", SAWarning)
        svc = RecommendationService(db)
        with patch.object(weather_service, "get_current_weather", _mock_weather()):
            recs = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", limit=1))
        assert len(recs) == 1
        persisted = svc.get_recommendation(recs[0].id, user.id)
        assert persisted.outfit is not None
        assert len(persisted.outfit.clothing_items) == 3

    bad = [
        str(w.message)
        for w in recorded
        if issubclass(w.category, SAWarning)
        and ("not in session" in str(w.message) or "Outfit.recommendations" in str(w.message))
    ]
    assert bad == []


def test_11_recommendation_status_responses_contain_valid_timestamps(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t11")
    _add_garment(db, user.id, "Shirt", "topwear", "White")
    _add_garment(db, user.id, "Pants", "bottomwear", "Navy")
    _add_garment(db, user.id, "Shoes", "footwear", "Brown")

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    with patch.object(weather_service, "get_current_weather", _mock_weather()), \
         patch("app.services.job_service.threading.Thread", return_value=type("T", (), {"start": lambda self: None})()):
        disp = client.post(
            "/api/v1/recommendations/generate-async",
            json={"occasion": "Everyday", "target_date": date.today().isoformat(), "limit": 1},
        )
        assert disp.status_code == 202
        job_id = disp.json()["job_id"]

        process_daily_recommendation_job(
            job_id=job_id,
            user_id=str(user.id),
            request_params={"occasion": "Everyday", "target_date": date.today().isoformat(), "limit": 1},
            db=db,
        )

        res = client.get(f"/api/v1/recommendations/jobs/{job_id}")
        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "completed"
        rec = body["recommendation"]
        assert rec is not None
        assert rec["created_at"] is not None
        assert rec["outfit"]["created_at"] is not None
        assert rec["outfit"]["updated_at"] is not None


def test_12_newly_authenticated_user_loads_wardrobe_with_stale_recovery_and_manual_finalization(db_ctx):
    db, engine, _ = db_ctx
    user = _mk_user(db, "t12")
    repo = WardrobeRepository(db)

    # 1. Manual POST item gets finalized analysis automatically
    manual = repo.create(user_id=user.id, name="Manual Denim Jacket", category="outerwear", color="Blue")
    assert manual.is_finalized is True
    assert manual.processing_status == "completed"

    # 2. Stale queued item (>120s) recovers cleanly WITHOUT N+1 re-query explosion
    stale = _add_garment(
        db, user.id, "Stuck Coat", "outerwear", "Black",
        processing_status="queued", is_finalized=False, review_required=False
    )
    stale.updated_at = datetime.now(timezone.utc) - timedelta(seconds=300)
    db.commit()

    token = create_access_token(str(user.id))
    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)

    queries = []
    event.listen(engine, "before_cursor_execute", lambda *args: queries.append(args[2]))

    resp = client.get("/api/v1/wardrobe", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    by_name = {d["name"]: d for d in data}
    assert by_name["Manual Denim Jacket"]["is_finalized"] is True
    assert by_name["Stuck Coat"]["processing_status"] == "manual_review_required"
    assert by_name["Stuck Coat"]["review_required"] is True
    # Bounded query count even when stale recovery commits
    assert len(queries) <= 10


def test_13_empty_wardrobe_user_gets_valid_empty_list(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t13")
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    resp = client.get("/api/v1/wardrobe")
    assert resp.status_code == 200
    assert resp.json() == []


def test_14_failed_wardrobe_request_recovers_safely_on_retry_without_aborted_tx(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t14")
    _add_garment(db, user.id, "Clean Shirt", "topwear", "White")

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)

    # First call fails transiently with DB OperationalError
    with patch("app.services.wardrobe_service.WardrobeService.get_wardrobe", side_effect=OperationalError("stmt", {}, Exception("conn lost"))):
        err_resp = client.get("/api/v1/wardrobe")
        assert err_resp.status_code == 503

    # Retry succeeds cleanly with 200
    retry_resp = client.get("/api/v1/wardrobe")
    assert retry_resp.status_code == 200
    assert len(retry_resp.json()) == 1


def test_15_cross_account_wardrobe_and_recommendation_isolation_no_leak(db_ctx):
    db, _, _ = db_ctx
    user_a = _mk_user(db, "t15_a")
    user_b = _mk_user(db, "t15_b")
    _add_garment(db, user_a.id, "User A Secret Blazer", "outerwear", "Burgundy")
    _add_garment(db, user_b.id, "User B Tee", "topwear", "White")

    app.dependency_overrides[get_db] = lambda: db
    client = TestClient(app)

    tok_a = create_access_token(str(user_a.id))
    tok_b = create_access_token(str(user_b.id))

    res_a = client.get("/api/v1/wardrobe", headers={"Authorization": f"Bearer {tok_a}"})
    res_b = client.get("/api/v1/wardrobe", headers={"Authorization": f"Bearer {tok_b}"})
    assert res_a.status_code == 200 and [x["name"] for x in res_a.json()] == ["User A Secret Blazer"]
    assert res_b.status_code == 200 and [x["name"] for x in res_b.json()] == ["User B Tee"]


def test_16_malformed_dates_and_alembic_migration_v1l9825o6m4i(db_ctx):
    db, _, _ = db_ctx
    user = _mk_user(db, "t16")
    garment = _add_garment(db, user.id, "Vintage Shirt", "topwear", "Cream")
    fv = dict(garment.analysis.feature_vector)
    fv["laundry"] = {"laundry_status": "clean", "last_worn_on": "not-a-valid-date"}
    garment.analysis.feature_vector = fv
    db.commit()

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    resp = client.get("/api/v1/wardrobe")
    assert resp.status_code == 200
    assert resp.json()[0]["last_worn_on"] is None

    # Verify Alembic migration v1l9825o6m4i upgrade & downgrade cleanly on SQLite
    mig_path = (
        Path(__file__).resolve().parent.parent
        / "alembic"
        / "versions"
        / "v1l9825o6m4i_add_rec_history_columns_and_indexes.py"
    )
    spec = importlib.util.spec_from_file_location("v1l9825o6m4i_mig", str(mig_path))
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)
    assert mig.revision == "v1l9825o6m4i" and mig.down_revision == "u0k8714n5l3h"

    eng = create_engine("sqlite:///:memory:")
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE recommendations (id TEXT PRIMARY KEY, user_id TEXT, occasion TEXT, created_at DATETIME)"))
        conn.execute(text("CREATE TABLE recommendation_feedback (id TEXT PRIMARY KEY, user_id TEXT, action TEXT, created_at DATETIME)"))
        from alembic.migration import MigrationContext
        from alembic.operations import Operations
        ctx = MigrationContext.configure(conn)
        mig.op = Operations(ctx)
        mig.upgrade()
        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(recommendations)")).fetchall()}
        assert {"target_date", "shown_to_user", "viewed_at", "outfit_fingerprint", "item_ids", "status"}.issubset(cols)
        mig.downgrade()
        cols_after = {r[1] for r in conn.execute(text("PRAGMA table_info(recommendations)")).fetchall()}
        assert "shown_to_user" not in cols_after
    eng.dispose()
