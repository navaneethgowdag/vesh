"""Tests for Part A (real-world recommendation intelligence) and Part B (API performance & reliability)."""

import asyncio
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
from app.models.clothing import Clothing
from app.models.clothing_analysis import ClothingAnalysis
from app.models.outfit import Outfit
from app.models.user import User
from app.models.user_preference import UserPreference
from app.models.wear_history import WearHistory
from app.models.weekly_plan import WeeklyPlan, WeeklyPlanDay
from app.services.auth_service import AuthService
from app.services.job_service import JobService
from app.services.recommendation_service import RecommendationService
from app.services.rotation_policy_service import (
    compute_outfit_fingerprint,
    evaluate_candidate_rotation,
)
from app.services.wardrobe_service import WardrobeService
from app.services.weekly_planner_service import WeeklyPlannerService


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _mk_user(db, suffix: str = "u1") -> User:
    user = User(
        id=uuid.uuid4(),
        email=f"{suffix}_{uuid.uuid4().hex[:6]}@example.com",
        username=f"{suffix}_{uuid.uuid4().hex[:6]}",
        password_hash="x",
        is_active=True,
    )
    db.add(user)
    db.flush()
    db.add(UserPreference(id=uuid.uuid4(), user_id=user.id, preferred_fits={"fits": ["regular"]}))
    db.commit()
    db.refresh(user)
    return user


def _mk_item(
    db,
    user_id: uuid.UUID,
    name: str,
    category: str,
    color: str = "Navy",
    occasion: str = "Office",
    suitable_occasions=None,
    formality: float = 0.65,
    laundry_status: str = "clean",
) -> Clothing:
    c = Clothing(
        id=uuid.uuid4(),
        user_id=user_id,
        name=name,
        category=category,
        subcategory=category,
        color=color,
        occasion=occasion,
        laundry_status=laundry_status,
        wear_count=0,
        wear_count_since_wash=0,
        processing_status="completed",
        processing_stage="completed",
        review_required=False,
    )
    analysis = ClothingAnalysis(
        id=uuid.uuid4(),
        clothing_id=c.id,
        occasion_tags=list(suitable_occasions or ["office", "everyday", "casual_outing"]),
        feature_vector={
            "is_finalized": True,
            "verified_attributes": {"name": name, "formality": formality},
        },
    )
    c.analysis = analysis
    db.add(c)
    db.flush()
    c.suitable_occasions = list(suitable_occasions or ["office", "everyday", "casual_outing"])
    c._update_vault_data("occasion_suitability_status", "suitable")
    db.commit()
    db.refresh(c)
    return c


# ---------------------------------------------------------------------------
# PART A — Recommendation Intelligence Tests
# ---------------------------------------------------------------------------

def test_rotation_prevents_consecutive_complete_outfit_and_primary_shirt_allows_shoes():
    today = date.today()
    yesterday = today - timedelta(days=1)

    class _Obj:
        def __init__(self, name, cat):
            self.id = uuid.uuid4()
            self.name = name
            self.category = cat
            self.subcategory = cat

    shirt1 = _Obj("White Oxford Shirt", "shirt")
    shirt2 = _Obj("Light Blue Poplin Shirt", "shirt")
    trousers1 = _Obj("Charcoal Trousers", "trousers")
    trousers2 = _Obj("Navy Chinos", "trousers")
    shoes1 = _Obj("Brown Leather Loafers", "shoes")
    watch1 = _Obj("Silver Watch", "watch")

    yesterday_fp = compute_outfit_fingerprint([shirt1, trousers1, shoes1, watch1])
    # Order-independent fingerprint check
    assert yesterday_fp == compute_outfit_fingerprint([watch1, shoes1, trousers1, shirt1])

    worn_items = {yesterday: {shirt1.id, trousers1.id, shoes1.id, watch1.id}}
    worn_fps = {yesterday: {yesterday_fp}}

    # 1. Exact same complete outfit is rejected on consecutive day
    ok_same, _, _ = evaluate_candidate_rotation(
        [shirt1, trousers1, shoes1, watch1],
        target_date=today,
        worn_items_by_date=worn_items,
        worn_fingerprints_by_date=worn_fps,
        small_wardrobe_mode=False,
        allow_exact_repeat=False,
    )
    assert ok_same is False

    # 2. Reusing same shirt1 with different trousers is heavily penalized vs fresh shirt2 + trousers2
    ok_repeat_shirt, pen_repeat_shirt, _ = evaluate_candidate_rotation(
        [shirt1, trousers2, shoes1, watch1],
        target_date=today,
        worn_items_by_date=worn_items,
        worn_fingerprints_by_date=worn_fps,
        small_wardrobe_mode=False,
    )
    ok_fresh_main, pen_fresh_main, reasons = evaluate_candidate_rotation(
        [shirt2, trousers2, shoes1, watch1],
        target_date=today,
        worn_items_by_date=worn_items,
        worn_fingerprints_by_date=worn_fps,
        small_wardrobe_mode=False,
    )
    assert ok_repeat_shirt and ok_fresh_main
    # 3. Shoes & watch reuse incurs 0 penalty on fresh main garments
    assert pen_fresh_main == 0.0
    assert pen_repeat_shirt > pen_fresh_main
    assert "Different main garments from yesterday." in reasons


def test_dirty_clothing_excluded_and_generation_does_not_increment_wear(db_session):
    user = _mk_user(db_session, "dirty")
    clean_shirt = _mk_item(db_session, user.id, "Clean White Shirt", "topwear", "White")
    dirty_shirt = _mk_item(db_session, user.id, "Dirty Blue Shirt", "topwear", "Blue", laundry_status="in_laundry")
    chinos = _mk_item(db_session, user.id, "Navy Chinos", "bottomwear", "Navy")
    shoes = _mk_item(db_session, user.id, "Brown Loafers", "footwear", "Brown")

    svc = RecommendationService(db_session)
    recs = asyncio.run(svc.generate_recommendations(
        user_id=user.id,
        occasion="Office",
        weather_preference="ignore",
        limit=1,
    ))
    assert len(recs) == 1
    chosen_ids = {i.id for i in recs[0].outfit.clothing_items}
    assert dirty_shirt.id not in chosen_ids
    assert clean_shirt.id in chosen_ids
    assert chinos.id in chosen_ids
    assert shoes.id in chosen_ids

    # Generated recommendation must NOT increment wear_count or create WearHistory
    db_session.refresh(clean_shirt)
    assert clean_shirt.wear_count == 0
    assert clean_shirt.wear_count_since_wash == 0
    assert db_session.query(WearHistory).filter(WearHistory.user_id == user.id).count() == 0

    # Confirmed wear DOES update WearHistory and wear_count
    svc.mark_outfit_as_worn(user_id=user.id, outfit_id=recs[0].outfit.id)
    db_session.refresh(clean_shirt)
    assert clean_shirt.wear_count >= 1
    assert db_session.query(WearHistory).filter(WearHistory.user_id == user.id).count() == 1


def test_unsupported_occasion_does_not_silently_become_everyday(db_session):
    user = _mk_user(db_session, "occ")
    svc = RecommendationService(db_session)
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(svc.generate_recommendations(
            user_id=user.id,
            occasion="Spacewalk Martian Gala",
            weather_preference="ignore",
        ))
    assert exc_info.value.status_code == 422


def test_different_occasions_receive_appropriate_outfits(db_session):
    user = _mk_user(db_session, "multiocc")
    gym_top = _mk_item(db_session, user.id, "Athletic Running Tee", "topwear", "Black", occasion="Gym", suitable_occasions=["gym"], formality=0.15)
    gym_bot = _mk_item(db_session, user.id, "Track Joggers", "bottomwear", "Grey", occasion="Gym", suitable_occasions=["gym"], formality=0.15)
    gym_shoe = _mk_item(db_session, user.id, "Running Sneakers", "footwear", "White", occasion="Gym", suitable_occasions=["gym"], formality=0.15)

    off_top = _mk_item(db_session, user.id, "Crisp Oxford Shirt", "topwear", "White", occasion="Office", suitable_occasions=["office"], formality=0.80)
    off_bot = _mk_item(db_session, user.id, "Tailored Trousers", "bottomwear", "Charcoal", occasion="Office", suitable_occasions=["office"], formality=0.80)
    off_shoe = _mk_item(db_session, user.id, "Leather Loafers", "footwear", "Black", occasion="Office", suitable_occasions=["office"], formality=0.80)

    svc = RecommendationService(db_session)
    gym_rec = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Gym", weather_preference="ignore", limit=1))
    off_rec = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Office", weather_preference="ignore", limit=1))

    gym_ids = {i.id for i in gym_rec[0].outfit.clothing_items}
    off_ids = {i.id for i in off_rec[0].outfit.clothing_items}
    assert {gym_top.id, gym_bot.id, gym_shoe.id} == gym_ids
    assert {off_top.id, off_bot.id, off_shoe.id} == off_ids


def test_daily_recommendation_respects_weekly_plan_and_no_duplicate_weekly_plans(db_session):
    user = _mk_user(db_session, "wk")
    _mk_item(db_session, user.id, "White Shirt", "topwear", "White")
    _mk_item(db_session, user.id, "Blue Shirt", "topwear", "Blue")
    _mk_item(db_session, user.id, "Navy Trousers", "bottomwear", "Navy")
    _mk_item(db_session, user.id, "Beige Chinos", "bottomwear", "Beige")
    _mk_item(db_session, user.id, "Brown Loafers", "footwear", "Brown")

    planner = WeeklyPlannerService(db_session)
    today = date.today()
    plan1 = asyncio.run(planner.generate_weekly_plan(user.id, week_start_date=today, force_regenerate=False))
    plan2 = asyncio.run(planner.generate_weekly_plan(user.id, week_start_date=today, force_regenerate=False))
    assert plan1.id == plan2.id
    assert db_session.query(WeeklyPlan).filter(WeeklyPlan.user_id == user.id).count() == 1
    assert len(plan1.days) == 7

    # Check consecutive planned outfits do not repeat identically when alternatives exist
    planned_fps = [
        compute_outfit_fingerprint(d.outfit.clothing_items)
        for d in sorted(plan1.days, key=lambda x: x.plan_date)
        if d.outfit and d.outfit.clothing_items
    ]
    for idx in range(1, len(planned_fps)):
        assert planned_fps[idx] != planned_fps[idx - 1]

    # Daily active recommendation respects today's planned outfit
    rec_svc = RecommendationService(db_session)
    active = rec_svc.get_active_recommendation(user_id=user.id, occasion="Everyday", target_date=today)
    today_day = next(d for d in plan1.days if d.plan_date == today)
    assert active is not None
    assert active.outfit_id == today_day.outfit_id
    assert active._custom_context.get("from_weekly_plan") is True


def test_small_wardrobe_still_produces_feasible_recommendation(db_session):
    user = _mk_user(db_session, "small")
    t1 = _mk_item(db_session, user.id, "Only Shirt", "topwear", "White")
    b1 = _mk_item(db_session, user.id, "Only Chinos", "bottomwear", "Navy")

    svc = RecommendationService(db_session)
    recs = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", weather_preference="ignore", limit=1))
    assert len(recs) == 1
    assert {t1.id, b1.id}.issubset({i.id for i in recs[0].outfit.clothing_items})


# ---------------------------------------------------------------------------
# PART B — API Performance & Reliability Tests
# ---------------------------------------------------------------------------

def test_wardrobe_retrieval_and_user_isolation(db_session):
    u1 = _mk_user(db_session, "iso1")
    u2 = _mk_user(db_session, "iso2")
    item1 = _mk_item(db_session, u1.id, "U1 Jacket", "outerwear", "Black")
    _mk_item(db_session, u2.id, "U2 Shirt", "topwear", "Red")

    ws = WardrobeService(db_session)
    with patch("app.services.clothing_processing_service.ClothingProcessingService.predict_original_garment") as mock_ml:
        u1_items = ws.get_wardrobe(user_id=u1.id, limit=20, offset=0)
        assert len(u1_items) == 1
        assert u1_items[0].id == item1.id
        mock_ml.assert_not_called()

    with pytest.raises(HTTPException) as exc_info:
        ws.get_item(item_id=item1.id, user_id=u2.id)
    assert exc_info.value.status_code == 403


def test_auth_and_async_recommendation_job_deduplication(db_session):
    auth = AuthService(db_session)
    user, token = auth.register(
        username=f"auth_{uuid.uuid4().hex[:6]}",
        email=f"auth_{uuid.uuid4().hex[:6]}@example.com",
        password="StrongPassword123!",
    )
    assert token
    authed_user, authed_token = auth.authenticate_user(user.username, "StrongPassword123!")
    assert authed_user.id == user.id
    assert authed_token

    # Deduplicate equivalent pending recommendation jobs without running full worker
    job_svc = JobService(db_session)
    with patch("app.jobs.recommendation_jobs.process_daily_recommendation_job", return_value={"status": "completed"}):
        j1 = job_svc.enqueue_recommendation_job(user.id, {"occasion": "Office", "target_date": date.today().isoformat()})
        j2 = job_svc.enqueue_recommendation_job(user.id, {"occasion": "Office", "target_date": date.today().isoformat()})
    assert j1["job_id"] == j2["job_id"]
