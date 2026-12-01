"""
End-to-End Automated Test Suite for:
1. Daily Outfit Recommendations (Occasion matching, Case A/B/C/D/E fallbacks)
2. Weekly Outfit Planner (7-day generation, occasion diversity, repetition prevention,
   per-day wardrobe-gap fallback, persistence, regeneration, failure propagation)
3. Integration (Imports, async jobs, HTTP 200 regeneration endpoint, retrieval)
"""

import asyncio
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core.database import SessionLocal
from app.core.taxonomy import normalize_occasion
from app.jobs.recommendation_jobs import (
    process_daily_recommendation_job,
    process_weekly_plan_job,
)
from app.main import app
from app.models.calendar_event import CalendarEvent
from app.models.clothing import Clothing
from app.models.user import User
from app.models.user_preference import UserPreference
from app.models.wear_history import WearHistory
from app.services.daily_suggestions_service import DailySuggestionsService
from app.services.extratrees_ranker_service import (
    ExtraTreesRankerService,
    _map_article_type,
)
from app.services.recommendation_service import RecommendationService
from app.services.weekly_planner_service import WeeklyPlannerService


@pytest.fixture
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.rollback()
        db.close()


@pytest.fixture(autouse=True)
def mock_weather_and_shopping():
    mock_weather = {
        "available": True,
        "city": "New York",
        "temp": 22.0,
        "feels_like": 22.0,
        "humidity": 50,
        "rain_probability": 0,
        "wind_speed": 5.0,
        "condition": "Clear",
        "is_sunny": True,
        "is_rainy": False,
        "is_cloudy": False,
    }
    mock_weekly = {
        (date.today() + timedelta(days=i)): dict(mock_weather)
        for i in range(-7, 14)
    }
    with (
        patch("app.services.weather_service.weather_service.get_current_weather", new=AsyncMock(return_value=mock_weather)),
        patch("app.services.weather_service.weather_service.get_weekly_forecast", new=AsyncMock(return_value=mock_weekly)),
        patch(
            "app.services.shopping.shopping_service.ShoppingRecommendationService.get_gap_recommendations",
            return_value={"recommendations": [], "provider_status": {"is_live_configured": False, "status": "mocked"}},
        ),
        patch(
            "app.services.extratrees_ranker_service.extratrees_ranker_service.predict_candidate_scores",
            return_value=None,
        ),
    ):
        yield


def _make_item(
    user_id: uuid.UUID,
    name: str,
    category: str,
    subcategory: str = "",
    color: str = "Navy",
    occasion: str = "Everyday",
    suitable_occasions: list | None = None,
    formality: float = 0.4,
) -> Clothing:
    return Clothing(
        id=uuid.uuid4(),
        user_id=user_id,
        name=name,
        category=category,
        subcategory=subcategory or category,
        color=color,
        occasion=occasion,
        suitable_occasions=suitable_occasions if suitable_occasions is not None else [occasion],
        formality=formality,
        review_required=False,
        is_finalized=True,
        processing_status="completed",
        laundry_status="clean",
        wear_count_since_wash=0,
        image_url=f"https://example.com/wardrobe/{uuid.uuid4().hex[:8]}.jpg",
    )


def _create_user(db, prefix: str = "e2e_rec") -> User:
    user = User(
        id=uuid.uuid4(),
        email=f"{prefix}_{uuid.uuid4().hex[:8]}@tailorbird.tech",
        username=f"{prefix}_{uuid.uuid4().hex[:8]}",
        password_hash="mock_hash",
    )
    db.add(user)
    db.commit()
    return user


def _add_rich_wardrobe(db, user_id: uuid.UUID) -> dict:
    items = {
        "casual_top1": _make_item(user_id, "White Cotton T-Shirt", "Tops", "T-Shirt", "White", "Everyday", ["Everyday", "College", "Casual Outing"], 0.25),
        "casual_top2": _make_item(user_id, "Olive Polo Shirt", "Tops", "Polo", "Olive", "Everyday", ["Everyday", "College", "Casual Outing", "Travel"], 0.35),
        "casual_top3": _make_item(user_id, "Light Blue Casual Shirt", "Tops", "Shirt", "Light Blue", "Casual Outing", ["Everyday", "College", "Casual Outing"], 0.40),
        "casual_bot1": _make_item(user_id, "Dark Denim Jeans", "Bottoms", "Jeans", "Blue", "Everyday", ["Everyday", "College", "Casual Outing"], 0.30),
        "casual_bot2": _make_item(user_id, "Khaki Chinos", "Bottoms", "Chinos", "Khaki", "Everyday", ["Everyday", "College", "Casual Outing", "Travel"], 0.45),
        "casual_shoe": _make_item(user_id, "White Leather Sneakers", "Footwear", "Sneakers", "White", "Everyday", ["Everyday", "College", "Casual Outing", "Travel"], 0.30),
        "office_top1": _make_item(user_id, "Crisp White Dress Shirt", "Tops", "Formal Shirt", "White", "Office", ["Office", "Business Meeting", "Presentation"], 0.75),
        "office_top2": _make_item(user_id, "Sky Blue Button-Down Shirt", "Tops", "Formal Shirt", "Blue", "Office", ["Office", "Business Meeting"], 0.72),
        "office_bot1": _make_item(user_id, "Charcoal Tailored Trousers", "Bottoms", "Trousers", "Charcoal", "Office", ["Office", "Business Meeting", "Presentation"], 0.80),
        "office_bot2": _make_item(user_id, "Navy Dress Trousers", "Bottoms", "Trousers", "Navy", "Office", ["Office", "Business Meeting"], 0.78),
        "office_shoe": _make_item(user_id, "Black Leather Oxford Shoes", "Footwear", "Formal Shoes", "Black", "Office", ["Office", "Business Meeting", "Formal Event"], 0.85),
        "gym_top": _make_item(user_id, "Black Dry-Fit Gym Tee", "Tops", "Activewear", "Black", "Gym", ["Gym", "Sports"], 0.10),
        "gym_bot": _make_item(user_id, "Grey Athletic Shorts", "Bottoms", "Shorts", "Grey", "Gym", ["Gym", "Sports"], 0.10),
        "gym_shoe": _make_item(user_id, "Running Sneakers", "Footwear", "Sports Shoes", "Black", "Gym", ["Gym", "Sports"], 0.15),
    }
    db.add_all(list(items.values()))
    db.commit()
    return items


# =========================================================================
# INTEGRATION: IMPORTS & TAXONOMY
# =========================================================================

def test_imports_and_shared_map_article_type():
    assert DailySuggestionsService is not None
    assert callable(_map_article_type)
    assert ExtraTreesRankerService._map_article_type is _map_article_type
    dummy = _make_item(uuid.uuid4(), "White Formal Shirt", "Tops", "Formal Shirt")
    assert _map_article_type(dummy) == "Shirt"


def test_occasion_taxonomy_aliases_normalized():
    for label in [
        "Everyday / Casual",
        "Office / Work",
        "College",
        "Party",
        "Date Night",
        "Wedding / Traditional",
        "Formal Events",
        "Gym / Workout",
        "Travel",
        "Outdoor Activities",
        "Dinner",
        "Special Occasions",
    ]:
        assert normalize_occasion(label) is not None, f"Failed to normalize '{label}'"


# =========================================================================
# DAILY RECOMMENDATIONS (CASES A, B, C, D, E)
# =========================================================================

def test_daily_perfect_occasion_match_and_different_occasions(db_session):
    user = _create_user(db_session, "daily_perfect")
    items = _add_rich_wardrobe(db_session, user.id)
    svc = RecommendationService(db_session)

    office_recs = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Office / Work", target_date=date.today(), limit=1, force_regenerate=True))
    gym_recs = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Gym / Workout", target_date=date.today(), limit=1, force_regenerate=True))

    assert len(office_recs) == 1 and office_recs[0].outfit is not None
    assert len(gym_recs) == 1 and gym_recs[0].outfit is not None

    office_ids = {c.id for c in office_recs[0].outfit.clothing_items}
    gym_ids = {c.id for c in gym_recs[0].outfit.clothing_items}
    all_user_ids = {v.id for v in items.values()}

    assert office_ids.issubset(all_user_ids)
    assert gym_ids.issubset(all_user_ids)
    assert office_ids != gym_ids
    assert items["gym_top"].id not in office_ids
    assert items["office_top1"].id not in gym_ids


def test_daily_alternative_occasion_match_case_c(db_session):
    user = _create_user(db_session, "daily_alt")
    # User only has Office / Smart Casual items, no items explicitly tagged "Dinner"
    top = _make_item(user.id, "Navy Button-Down Shirt", "Tops", "Shirt", "Navy", "Office", ["Office"], 0.70)
    bot = _make_item(user.id, "Charcoal Trousers", "Bottoms", "Trousers", "Charcoal", "Office", ["Office"], 0.72)
    shoe = _make_item(user.id, "Brown Leather Loafers", "Footwear", "Loafers", "Brown", "Office", ["Office"], 0.70)
    db_session.add_all([top, bot, shoe])
    db_session.commit()

    svc = RecommendationService(db_session)
    recs = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Dinner", target_date=date.today(), limit=1, force_regenerate=True))

    assert len(recs) == 1
    rec = recs[0]
    assert rec.outfit is not None
    assert rec.status != "no_items"
    ctx = getattr(rec, "_custom_context", None) or getattr(rec, "context", {})
    assert ctx.get("fallback_level") == "alternative_occasion"
    assert ctx.get("is_alternative") is True
    reasons = getattr(rec, "_custom_reasons", None) or getattr(rec, "reasons", [])
    assert any("alternative recommendation" in r.lower() for r in reasons)


def test_daily_repeated_clothing_prefers_alternatives_case_b(db_session):
    user = _create_user(db_session, "daily_rep_alt")
    top1 = _make_item(user.id, "White Shirt", "Tops", "Shirt", "White", "Everyday", ["Everyday"], 0.35)
    top2 = _make_item(user.id, "Olive Polo", "Tops", "Polo", "Olive", "Everyday", ["Everyday"], 0.35)
    bot1 = _make_item(user.id, "Blue Jeans", "Bottoms", "Jeans", "Blue", "Everyday", ["Everyday"], 0.30)
    bot2 = _make_item(user.id, "Khaki Chinos", "Bottoms", "Chinos", "Khaki", "Everyday", ["Everyday"], 0.40)
    shoe = _make_item(user.id, "White Sneakers", "Footwear", "Sneakers", "White", "Everyday", ["Everyday"], 0.30)
    db_session.add_all([top1, top2, bot1, bot2, shoe])
    db_session.commit()

    svc = RecommendationService(db_session)
    # Day 1 recommendation
    recs1 = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", target_date=date.today(), limit=1, force_regenerate=True))
    assert recs1 and recs1[0].outfit
    first_main_ids = {c.id for c in recs1[0].outfit.clothing_items if c.category in ("Tops", "Bottoms")}

    # Day 2 recommendation should avoid repeating the exact same outfit
    recs2 = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", target_date=date.today() + timedelta(days=1), limit=1, force_regenerate=True))
    assert recs2 and recs2[0].outfit
    second_main_ids = {c.id for c in recs2[0].outfit.clothing_items if c.category in ("Tops", "Bottoms")}
    assert first_main_ids != second_main_ids


def test_daily_repeated_clothing_no_alternatives_explains_repetition_case_b(db_session):
    user = _create_user(db_session, "daily_rep_none")
    top = _make_item(user.id, "Only Shirt", "Tops", "Shirt", "White", "Everyday", ["Everyday"], 0.35)
    bot = _make_item(user.id, "Only Jeans", "Bottoms", "Jeans", "Blue", "Everyday", ["Everyday"], 0.30)
    shoe = _make_item(user.id, "Only Sneakers", "Footwear", "Sneakers", "White", "Everyday", ["Everyday"], 0.30)
    db_session.add_all([top, bot, shoe])
    db_session.commit()

    svc = RecommendationService(db_session)
    # First recommendation
    r1 = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", target_date=date.today(), limit=1, force_regenerate=True))
    assert r1 and r1[0].outfit

    # Mark outfit as worn yesterday in WearHistory and request today
    wh = WearHistory(user_id=user.id, outfit_id=r1[0].outfit.id, worn_at=datetime.now(timezone.utc) - timedelta(days=1))
    db_session.add(wh)
    db_session.commit()

    r2 = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", target_date=date.today(), limit=1, force_regenerate=True))
    assert r2 and r2[0].outfit is not None
    assert r2[0].is_reused is True
    assert "limited alternatives" in (r2[0].reused_reason or "").lower()


def test_daily_no_matching_clothing_returns_wardrobe_gap_case_d(db_session):
    user = _create_user(db_session, "daily_gap")
    # Only casual gym wear; request Wedding / Traditional
    gym_top = _make_item(user.id, "Gym Tank", "Tops", "Activewear", "Black", "Gym", ["Gym"], 0.10)
    gym_bot = _make_item(user.id, "Gym Shorts", "Bottoms", "Shorts", "Grey", "Gym", ["Gym"], 0.10)
    db_session.add_all([gym_top, gym_bot])
    db_session.commit()

    svc = RecommendationService(db_session)
    recs = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Wedding / Traditional", target_date=date.today(), limit=1, force_regenerate=True))

    assert len(recs) == 1
    rec = recs[0]
    assert rec.status == "no_items"
    assert rec.outfit_id is None
    assert rec.empty_reason is not None
    assert rec.empty_reason.get("status") == "WARDROBE_GAP"
    assert rec.empty_reason.get("requested_occasion")
    assert rec.empty_reason.get("missing_categories")
    assert rec.empty_reason.get("suggested_additions")


def test_daily_partial_outfit_missing_footwear_case_e(db_session):
    user = _create_user(db_session, "daily_partial")
    top = _make_item(user.id, "Oxford Shirt", "Tops", "Shirt", "White", "Everyday", ["Everyday"], 0.40)
    bot = _make_item(user.id, "Chino Pants", "Bottoms", "Chinos", "Khaki", "Everyday", ["Everyday"], 0.40)
    db_session.add_all([top, bot])
    db_session.commit()

    svc = RecommendationService(db_session)
    recs = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", target_date=date.today(), limit=1, force_regenerate=True))

    assert len(recs) == 1
    rec = recs[0]
    assert rec.status == "partial_outfit"
    assert rec.can_wear is False
    assert "footwear" in (rec.missing_slots or [])


# =========================================================================
# WEEKLY RECOMMENDATIONS & REGENERATION
# =========================================================================

def test_weekly_plan_seven_days_variety_and_persistence(db_session):
    user = _create_user(db_session, "weekly_rich")
    items = _add_rich_wardrobe(db_session, user.id)
    all_user_ids = {v.id for v in items.values()}

    # Configure routine with varied occasions
    pref = UserPreference(
        user_id=user.id,
        weekly_routine=[
            {"day": "Monday", "activity": "Office", "dress_code": "smart_casual"},
            {"day": "Tuesday", "activity": "Office", "dress_code": "smart_casual"},
            {"day": "Wednesday", "activity": "Gym", "dress_code": "athletic"},
            {"day": "Thursday", "activity": "College", "dress_code": "casual"},
            {"day": "Friday", "activity": "Office", "dress_code": "smart_casual"},
            {"day": "Saturday", "activity": "Outing", "dress_code": "casual"},
            {"day": "Sunday", "activity": "Rest", "dress_code": "casual"},
        ],
    )
    db_session.add(pref)
    db_session.commit()

    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, force_regenerate=True))

    assert plan is not None
    assert len(plan.days) == 7
    outfit_fps = []
    prev_primary_ids = set()

    for d in plan.days:
        assert d.status == "planned"
        assert d.outfit_id is not None
        assert d.outfit is not None
        c_ids = {ci.id for ci in d.outfit.clothing_items}
        assert len(c_ids) >= 2
        assert c_ids.issubset(all_user_ids)
        outfit_fps.append(frozenset(c_ids))

        cur_primary_ids = {ci.id for ci in d.outfit.clothing_items if ci.category in ("Tops", "Bottoms")}
        if prev_primary_ids and len(items) >= 6:
            # Should not repeat the exact same complete outfit on consecutive days
            assert cur_primary_ids != prev_primary_ids or len(outfit_fps) < 2
        prev_primary_ids = cur_primary_ids

    # Check retrieved plan from DB has populated clothing items
    retrieved = planner.get_plan(user.id, plan.week_start_date)
    assert retrieved is not None
    assert all(day.outfit is not None and len(day.outfit.clothing_items) >= 2 for day in retrieved.days)


def test_weekly_plan_one_day_wardrobe_gap_others_succeed(db_session):
    user = _create_user(db_session, "weekly_one_gap")
    _add_rich_wardrobe(db_session, user.id)

    # Set Wednesday to Wedding (no wedding wear in wardrobe)
    pref = UserPreference(
        user_id=user.id,
        weekly_routine=[
            {"day": "Monday", "activity": "Office", "dress_code": "smart_casual"},
            {"day": "Tuesday", "activity": "Everyday", "dress_code": "casual"},
            {"day": "Wednesday", "activity": "Wedding", "dress_code": "festive"},
            {"day": "Thursday", "activity": "Office", "dress_code": "smart_casual"},
            {"day": "Friday", "activity": "College", "dress_code": "casual"},
            {"day": "Saturday", "activity": "Everyday", "dress_code": "casual"},
            {"day": "Sunday", "activity": "Everyday", "dress_code": "casual"},
        ],
    )
    db_session.add(pref)
    db_session.commit()

    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, force_regenerate=True))

    assert len(plan.days) == 7
    wednesday = next(d for d in plan.days if d.plan_date.strftime("%A") == "Wednesday")
    assert wednesday.status == "needs_manual_selection"
    assert wednesday.outfit_id is None
    assert wednesday.explanation_data.get("status") == "WARDROBE_GAP"

    other_days = [d for d in plan.days if d.id != wednesday.id]
    assert all(d.status == "planned" and d.outfit_id is not None for d in other_days)


def test_weekly_regenerate_day_endpoint_and_gap_handling(db_session):
    user = _create_user(db_session, "weekly_regen_ep")
    _add_rich_wardrobe(db_session, user.id)

    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, force_regenerate=True))
    target_day = plan.days[0]
    other_day_outfit_ids = {d.id: d.outfit_id for d in plan.days if d.id != target_day.id}

    from app.api.deps import get_db

    def _override_db():
        yield db_session

    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)
        resp = client.post(f"/api/v1/planner/weekly/{plan.id}/days/{target_day.id}/regenerate")
        assert resp.status_code == 200, resp.text
        payload = resp.json()
        assert payload["id"] == str(target_day.id)
        assert payload["status"] == "planned"
        assert payload["outfit"] is not None
        assert len(payload["outfit"]["clothing_items"]) >= 2

        db_session.expire_all()
        refreshed = planner.get_plan(user.id, plan.week_start_date)
        for d in refreshed.days:
            if d.id in other_day_outfit_ids:
                assert d.outfit_id == other_day_outfit_ids[d.id]
    finally:
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(get_db, None)

    # Also test regenerate_day handles wardrobe gap gracefully without HTTP 500/422
    pref = UserPreference(
        user_id=user.id,
        weekly_routine=[{"day": target_day.plan_date.strftime("%A"), "activity": "Wedding", "dress_code": "festive"}],
    )
    db_session.add(pref)
    db_session.commit()

    regen_gap_day = asyncio.run(planner.regenerate_day(user.id, plan.id, target_day.id))
    assert regen_gap_day.status == "needs_manual_selection"
    assert regen_gap_day.outfit_id is None
    assert regen_gap_day.explanation_data.get("status") == "WARDROBE_GAP"


def test_weekly_empty_candidate_generation_raises_on_failure(db_session):
    user = _create_user(db_session, "weekly_fail_prop")
    _add_rich_wardrobe(db_session, user.id)
    planner = WeeklyPlannerService(db_session)

    with patch.object(planner.rec_service, "generate_recommendations", side_effect=RuntimeError("boom")):
        with pytest.raises(RuntimeError, match="candidate generation failed"):
            asyncio.run(planner.generate_weekly_plan(user.id, force_regenerate=True))


# =========================================================================
# INTEGRATION: ASYNC JOBS
# =========================================================================

def test_async_daily_and_weekly_jobs_complete(db_session):
    user = _create_user(db_session, "async_jobs")
    _add_rich_wardrobe(db_session, user.id)

    daily_job_id = str(uuid.uuid4())
    daily_res = process_daily_recommendation_job(
        job_id=daily_job_id,
        user_id=str(user.id),
        request_params={"occasion": "Office / Work", "target_date": date.today().isoformat()},
        db=db_session,
    )
    assert daily_res["recommendation_id"] is not None
    assert daily_res["status"] in ("active", "reused", "partial_outfit")

    weekly_job_id = str(uuid.uuid4())
    weekly_res = process_weekly_plan_job(
        job_id=weekly_job_id,
        user_id=str(user.id),
        week_start_date=None,
        force_regenerate=True,
        db=db_session,
    )
    assert weekly_res["plan_id"] is not None
    assert weekly_res["days_count"] == 7
    assert weekly_res["planned_days_count"] == 7


# =========================================================================
# WEEKLY VARIETY, 5-LEVEL FALLBACK & DIVERSITY OPTIMIZATION
# =========================================================================

def test_weekly_plan_maximizes_unique_garments_when_inventory_sufficient(db_session):
    """7+ tops, 7+ bottoms, 7+ shoes -> 7 unique complete outfits, 7 unique tops, 7 unique bottoms."""
    user = _create_user(db_session, "weekly_max_var")
    tops = [
        _make_item(user.id, f"Everyday Top {i}", "Tops", "Shirt" if i % 2 == 0 else "Polo", ["White", "Blue", "Olive", "Navy", "Beige", "Grey", "Black"][i], "Everyday", ["Everyday"], 0.35)
        for i in range(7)
    ]
    bottoms = [
        _make_item(user.id, f"Everyday Bottom {i}", "Bottoms", "Chinos" if i % 2 == 0 else "Jeans", ["Navy", "Khaki", "Black", "Grey", "Olive", "Charcoal", "Denim"][i], "Everyday", ["Everyday"], 0.35)
        for i in range(7)
    ]
    shoes = [
        _make_item(user.id, f"Everyday Shoe {i}", "Footwear", "Sneakers" if i % 2 == 0 else "Loafers", ["White", "Black", "Brown", "Navy", "Grey", "Tan", "Olive"][i], "Everyday", ["Everyday"], 0.35)
        for i in range(7)
    ]
    db_session.add_all(tops + bottoms + shoes)
    db_session.commit()

    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, force_regenerate=True))

    assert len(plan.days) == 7
    outfit_fps = []
    used_top_ids = set()
    used_bot_ids = set()
    for d in plan.days:
        assert d.status == "planned"
        items = list(d.outfit.clothing_items)
        outfit_fps.append(frozenset(i.id for i in items))
        for it in items:
            if it.category == "Tops":
                used_top_ids.add(it.id)
            elif it.category == "Bottoms":
                used_bot_ids.add(it.id)

    assert len(set(outfit_fps)) == 7, "All 7 days must have unique complete outfits"
    assert len(used_top_ids) == 7, "Should use 7 distinct tops when 7 are available"
    assert len(used_bot_ids) == 7, "Should use 7 distinct bottoms when 7 are available"


def test_weekly_plan_level2_repeats_shoes_while_keeping_tops_bottoms_unique(db_session):
    """7 tops, 7 bottoms, only 1 pair of shoes -> Level 2 allows shoes to repeat while tops/bottoms stay unique."""
    user = _create_user(db_session, "weekly_lvl2_shoes")
    tops = [_make_item(user.id, f"Shirt {i}", "Tops", "Shirt", "White", "Everyday", ["Everyday"], 0.35) for i in range(7)]
    bottoms = [_make_item(user.id, f"Chinos {i}", "Bottoms", "Chinos", "Navy", "Everyday", ["Everyday"], 0.35) for i in range(7)]
    only_shoe = _make_item(user.id, "White Sneakers", "Footwear", "Sneakers", "White", "Everyday", ["Everyday"], 0.30)
    db_session.add_all(tops + bottoms + [only_shoe])
    db_session.commit()

    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, force_regenerate=True))

    assert len(plan.days) == 7
    used_tops = set()
    used_bots = set()
    outfit_fps = set()
    for d in plan.days:
        assert d.status == "planned"
        c_ids = frozenset(i.id for i in d.outfit.clothing_items)
        outfit_fps.add(c_ids)
        assert only_shoe.id in c_ids
        for it in d.outfit.clothing_items:
            if it.category == "Tops":
                used_tops.add(it.id)
            elif it.category == "Bottoms":
                used_bots.add(it.id)

    assert len(outfit_fps) == 7
    assert len(used_tops) == 7
    assert len(used_bots) == 7


def test_weekly_plan_small_wardrobe_fallback_never_repeats_complete_outfit(db_session):
    """3 tops x 3 bottoms x 1 shoe = 9 unique combos -> 7 unique complete outfits, no consecutive primary garment repeat."""
    user = _create_user(db_session, "weekly_small_fb")
    tops = [_make_item(user.id, f"Top {i}", "Tops", "Shirt", ["White", "Blue", "Olive"][i], "Everyday", ["Everyday"], 0.35) for i in range(3)]
    bottoms = [_make_item(user.id, f"Bottom {i}", "Bottoms", "Jeans", ["Navy", "Black", "Grey"][i], "Everyday", ["Everyday"], 0.35) for i in range(3)]
    shoe = _make_item(user.id, "Sneakers", "Footwear", "Sneakers", "White", "Everyday", ["Everyday"], 0.30)
    db_session.add_all(tops + bottoms + [shoe])
    db_session.commit()

    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, force_regenerate=True))

    assert len(plan.days) == 7
    outfit_fps = [frozenset(i.id for i in d.outfit.clothing_items) for d in plan.days]
    assert len(set(outfit_fps)) == 7, "Small wardrobe with 9 combos must not repeat complete outfits"

    # Consecutive days should not repeat primary garments
    for idx in range(1, len(plan.days)):
        prev_main = {i.id for i in plan.days[idx - 1].outfit.clothing_items if i.category in ("Tops", "Bottoms")}
        cur_main = {i.id for i in plan.days[idx].outfit.clothing_items if i.category in ("Tops", "Bottoms")}
        assert prev_main.isdisjoint(cur_main), f"Consecutive primary garment repeat between day {idx-1} and {idx}"


def test_weekly_regenerate_day_avoids_duplicating_other_days(db_session):
    """Regenerating one day picks a distinct outfit not already used on any other day of the week."""
    user = _create_user(db_session, "weekly_regen_nodup")
    tops = [_make_item(user.id, f"Regen Top {i}", "Tops", "Shirt", "White", "Everyday", ["Everyday"], 0.35) for i in range(4)]
    bottoms = [_make_item(user.id, f"Regen Bottom {i}", "Bottoms", "Chinos", "Navy", "Everyday", ["Everyday"], 0.35) for i in range(4)]
    shoe = _make_item(user.id, "Regen Sneakers", "Footwear", "Sneakers", "White", "Everyday", ["Everyday"], 0.30)
    db_session.add_all(tops + bottoms + [shoe])
    db_session.commit()

    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, force_regenerate=True))
    target_day = plan.days[0]
    other_fps = {frozenset(i.id for i in d.outfit.clothing_items) for d in plan.days[1:]}

    regen_day = asyncio.run(planner.regenerate_day(user.id, plan.id, target_day.id))
    regen_fp = frozenset(i.id for i in regen_day.outfit.clothing_items)
    assert regen_fp not in other_fps


# =========================================================================
# MULTI-OCCASION GARMENT UTILIZATION & DAILY/WEEKLY NON-REPETITION
# =========================================================================

def test_multi_occasion_metadata_drives_daily_and_borderline_matching(db_session):
    """
    One garment matching multiple upload-time occasions (`suitable_occasions`,
    `analysis.occasion_tags`, `usages`, and `possibly_suitable_occasions`)
    must qualify across all of its predefined occasions and power Case C smart fallback.
    """
    from app.models.clothing_analysis import ClothingAnalysis

    user = _create_user(db_session, "multi_occ_daily")
    # Shirt matches Everyday, Office, Date, Casual Outing via explicit upload suitable_occasions
    multi_shirt = _make_item(
        user.id,
        "Versatile Knit Linen Top",
        "Tops",
        "Tops",
        "Olive",
        occasion="Everyday",
        suitable_occasions=["Everyday", "Office", "Date Night", "Casual Outing"],
        formality=0.58,
    )
    # Bottom matches via analysis.occasion_tags + usages (without setting vault suitable_occasions)
    multi_trouser = Clothing(
        id=uuid.uuid4(),
        user_id=user.id,
        name="Tailored Navy Bottoms",
        category="Bottoms",
        subcategory="Trousers",
        color="Navy",
        occasion="Office",
        usages=["Smart Casual", "Formal"],
        formality=0.72,
        review_required=False,
        is_finalized=True,
        processing_status="completed",
        laundry_status="clean",
        image_url="https://example.com/wardrobe/navytrouser.jpg",
    )
    multi_trouser.analysis = ClothingAnalysis(
        clothing_id=multi_trouser.id,
        occasion_tags=["office", "date", "casual_outing"],
        feature_vector={"is_finalized": True},
    )
    loafers = _make_item(
        user.id,
        "Brown Leather Loafers",
        "Footwear",
        "Loafers",
        "Brown",
        occasion="Office",
        suitable_occasions=["Everyday", "Office", "Date Night", "Casual Outing"],
        formality=0.68,
    )
    db_session.add_all([multi_shirt, multi_trouser, loafers])
    db_session.commit()

    svc = RecommendationService(db_session)
    for req_occ in ("Office / Work", "Date Night", "Casual Outing"):
        recs = asyncio.run(
            svc.generate_recommendations(
                user_id=user.id,
                occasion=req_occ,
                target_date=date.today(),
                limit=1,
                force_regenerate=True,
            )
        )
        assert recs and recs[0].outfit is not None, f"Expected valid outfit for {req_occ}"
        chosen = {ci.id for ci in recs[0].outfit.clothing_items}
        assert multi_shirt.id in chosen and multi_trouser.id in chosen

    # Test possibly_suitable_occasions Case C smart fallback:
    # Remove trousers from user2 so only dark denim with possibly_suitable_occasions=['office'] remains
    user2 = _create_user(db_session, "multi_occ_possible")
    office_shirt = _make_item(user2.id, "White Crisp Shirt", "Tops", "Formal Shirt", "White", "Office", ["Office"], 0.75)
    smart_jeans = Clothing(
        id=uuid.uuid4(),
        user_id=user2.id,
        name="Dark Selvedge Denim",
        category="Bottoms",
        subcategory="Jeans",
        color="Navy",
        occasion="Casual Outing",
        suitable_occasions=["everyday", "casual_outing"],
        formality=0.52,
        review_required=False,
        is_finalized=True,
        processing_status="completed",
        laundry_status="clean",
        image_url="https://example.com/wardrobe/darkjeans.jpg",
    )
    smart_jeans.analysis = ClothingAnalysis(
        clothing_id=smart_jeans.id,
        occasion_tags=["everyday", "casual_outing"],
        feature_vector={
            "is_finalized": True,
            "vault": {
                "suitable_occasions": ["everyday", "casual_outing"],
                "possibly_suitable_occasions": ["office", "date"],
            },
        },
    )
    office_shoe = _make_item(user2.id, "Black Oxford Shoes", "Footwear", "Oxford", "Black", "Office", ["Office", "Casual Outing"], 0.80)
    db_session.add_all([office_shirt, smart_jeans, office_shoe])
    db_session.commit()

    svc2 = RecommendationService(db_session)
    recs_case_c = asyncio.run(
        svc2.generate_recommendations(
            user_id=user2.id,
            occasion="Office / Work",
            target_date=date.today(),
            limit=1,
            force_regenerate=True,
        )
    )
    assert recs_case_c and recs_case_c[0].outfit is not None
    chosen_c = {ci.id for ci in recs_case_c[0].outfit.clothing_items}
    assert smart_jeans.id in chosen_c and office_shirt.id in chosen_c
    assert recs_case_c[0].context.get("is_alternative") is True


def test_daily_async_and_sync_regenerations_never_repeat_outfits(db_session):
    """Consecutive daily generations and async force_regenerate runs must rotate without repeating."""
    user = _create_user(db_session, "daily_norepeat_multi")
    tops = [
        _make_item(user.id, "White Casual Shirt", "Tops", "Shirt", "White", "Everyday", ["Everyday", "Office", "Casual Outing"], 0.48),
        _make_item(user.id, "Olive Polo Shirt", "Tops", "Polo", "Olive", "Everyday", ["Everyday", "Casual Outing"], 0.40),
        _make_item(user.id, "Sky Blue Oxford", "Tops", "Shirt", "Blue", "Everyday", ["Everyday", "Office", "Casual Outing"], 0.55),
    ]
    bots = [
        _make_item(user.id, "Navy Chinos", "Bottoms", "Chinos", "Navy", "Everyday", ["Everyday", "Office"], 0.50),
        _make_item(user.id, "Khaki Chinos", "Bottoms", "Chinos", "Khaki", "Everyday", ["Everyday", "Casual Outing"], 0.45),
        _make_item(user.id, "Charcoal Trousers", "Bottoms", "Trousers", "Grey", "Everyday", ["Everyday", "Office"], 0.55),
    ]
    shoes = [
        _make_item(user.id, "White Sneakers", "Footwear", "Sneakers", "White", "Everyday", ["Everyday", "Casual Outing"], 0.35),
        _make_item(user.id, "Brown Loafers", "Footwear", "Loafers", "Brown", "Everyday", ["Everyday", "Office", "Casual Outing"], 0.60),
    ]
    db_session.add_all(tops + bots + shoes)
    db_session.commit()

    # Step 1: initial async job creates a recommendation (before poll marks shown_to_user=True)
    res1 = process_daily_recommendation_job(
        job_id=str(uuid.uuid4()),
        user_id=str(user.id),
        request_params={"occasion": "Everyday", "target_date": date.today().isoformat(), "force_regenerate": False},
        db=db_session,
    )
    svc = RecommendationService(db_session)
    rec1 = svc.get_recommendation(uuid.UUID(res1["recommendation_id"]), user.id)
    seen_fps = {frozenset(i.id for i in rec1.outfit.clothing_items)}

    # Step 2..4: consecutive force_regenerate calls (both async and sync) must produce distinct outfits
    res2 = process_daily_recommendation_job(
        job_id=str(uuid.uuid4()),
        user_id=str(user.id),
        request_params={"occasion": "Everyday", "target_date": date.today().isoformat(), "force_regenerate": True},
        db=db_session,
    )
    rec2 = svc.get_recommendation(uuid.UUID(res2["recommendation_id"]), user.id)
    fp2 = frozenset(i.id for i in rec2.outfit.clothing_items)
    assert fp2 not in seen_fps
    seen_fps.add(fp2)

    for _ in range(2):
        recs = asyncio.run(
            svc.generate_recommendations(
                user_id=user.id,
                occasion="Everyday",
                target_date=date.today(),
                force_regenerate=True,
                limit=1,
            )
        )
        fp = frozenset(i.id for i in recs[0].outfit.clothing_items)
        assert fp not in seen_fps, "Repeated outfit fingerprint during daily regeneration"
        seen_fps.add(fp)


def test_weekly_planner_rotates_multi_occasion_items_and_avoids_prior_daily_rec(db_session):
    """
    Weekly planner must leverage multi-occasion predefined garment metadata to achieve
    7 distinct outfits AND avoid repeating recent shown daily recommendations or prior week outfits.
    """
    from app.models.outfit import Outfit
    from app.models.recommendation import Recommendation
    from app.services.rotation_policy_service import compute_outfit_fingerprint

    user = _create_user(db_session, "weekly_multi_occ_hist")
    t_spec_office = _make_item(user.id, "White Formal Shirt", "Tops", "Formal Shirt", "White", "Office", ["Office"], 0.75)
    t_multi_1 = _make_item(user.id, "Blue Oxford Shirt", "Tops", "Shirt", "Blue", "Everyday", ["Everyday", "Office", "Date Night", "Casual Outing", "Travel"], 0.55)
    t_multi_2 = _make_item(user.id, "Olive Merino Polo", "Tops", "Polo", "Olive", "Everyday", ["Everyday", "Office", "Casual Outing", "College", "Travel"], 0.50)
    t_multi_3 = _make_item(user.id, "Beige Linen Shirt", "Tops", "Shirt", "Beige", "Casual Outing", ["Everyday", "Casual Outing", "Date Night", "College", "Travel"], 0.48)
    t_multi_4 = _make_item(user.id, "Grey Knit Sweater", "Tops", "Sweater", "Grey", "Everyday", ["Everyday", "Office", "College", "Travel"], 0.50)
    t_casual_1 = _make_item(user.id, "Navy Crew Tee", "Tops", "T-Shirt", "Navy", "Everyday", ["Everyday", "College", "Travel"], 0.30)
    t_casual_2 = _make_item(user.id, "Black Henley Tee", "Tops", "T-Shirt", "Black", "Everyday", ["Everyday", "Casual Outing", "College"], 0.35)
    t_date_extra = _make_item(user.id, "Charcoal Tailored Shirt", "Tops", "Shirt", "Charcoal", "Date Night", ["Office", "Date Night", "Casual Outing"], 0.65)

    b_office_1 = _make_item(user.id, "Charcoal Trousers", "Bottoms", "Trousers", "Charcoal", "Office", ["Office", "Date Night"], 0.78)
    b_office_2 = _make_item(user.id, "Navy Trousers", "Bottoms", "Trousers", "Navy", "Office", ["Office", "Date Night", "Casual Outing"], 0.72)
    b_multi_1 = _make_item(user.id, "Khaki Chinos", "Bottoms", "Chinos", "Khaki", "Everyday", ["Everyday", "Office", "Casual Outing", "College", "Travel"], 0.52)
    b_multi_2 = _make_item(user.id, "Stone Chinos", "Bottoms", "Chinos", "Beige", "Everyday", ["Everyday", "Office", "Casual Outing", "College"], 0.50)
    b_multi_3 = _make_item(user.id, "Olive Chinos", "Bottoms", "Chinos", "Olive", "Everyday", ["Everyday", "Casual Outing", "College", "Travel"], 0.48)
    b_casual_1 = _make_item(user.id, "Dark Jeans", "Bottoms", "Jeans", "Denim Blue", "Everyday", ["Everyday", "College", "Casual Outing", "Date Night", "Travel"], 0.40)
    b_casual_2 = _make_item(user.id, "Black Jeans", "Bottoms", "Jeans", "Black", "Everyday", ["Everyday", "Casual Outing", "Date Night", "College"], 0.45)

    s_office = _make_item(user.id, "Black Derbies", "Footwear", "Formal Shoes", "Black", "Office", ["Office", "Date Night"], 0.80)
    s_loafer = _make_item(user.id, "Brown Loafers", "Footwear", "Loafers", "Brown", "Everyday", ["Everyday", "Office", "Casual Outing", "Date Night"], 0.62)
    s_sneaker = _make_item(user.id, "White Sneakers", "Footwear", "Sneakers", "White", "Everyday", ["Everyday", "College", "Casual Outing", "Travel"], 0.35)

    all_items = [
        t_spec_office, t_multi_1, t_multi_2, t_multi_3, t_multi_4, t_casual_1, t_casual_2, t_date_extra,
        b_office_1, b_office_2, b_multi_1, b_multi_2, b_multi_3, b_casual_1, b_casual_2,
        s_office, s_loafer, s_sneaker,
    ]
    pref = UserPreference(
        user_id=user.id,
        weekly_routine=[
            {"day": "Monday", "activity": "Office", "dress_code": "smart_casual"},
            {"day": "Tuesday", "activity": "Office", "dress_code": "smart_casual"},
            {"day": "Wednesday", "activity": "College", "dress_code": "casual"},
            {"day": "Thursday", "activity": "Date Night", "dress_code": "smart_casual"},
            {"day": "Friday", "activity": "Office", "dress_code": "smart_casual"},
            {"day": "Saturday", "activity": "Outing", "dress_code": "casual"},
            {"day": "Sunday", "activity": "Travel", "dress_code": "casual"},
        ],
    )
    db_session.add_all(all_items + [pref])
    db_session.flush()

    # Simulate a daily recommendation already shown yesterday using t_spec_office + b_office_1 + s_office
    prior_items = [t_spec_office, b_office_1, s_office]
    prior_fp = compute_outfit_fingerprint(prior_items)
    prior_outfit = Outfit(id=uuid.uuid4(), user_id=user.id, name="Recent Daily Look", occasion="Office", season="All-Season")
    prior_outfit.clothing_items = prior_items
    db_session.add(prior_outfit)
    db_session.flush()
    db_session.add(
        Recommendation(
            id=uuid.uuid4(),
            user_id=user.id,
            outfit_id=prior_outfit.id,
            occasion="Office",
            shown_to_user=True,
            target_date=date.today() - timedelta(days=1),
            outfit_fingerprint=prior_fp,
            item_ids=[str(i.id) for i in prior_items],
            created_at=datetime.now(timezone.utc) - timedelta(days=1),
        )
    )
    db_session.commit()

    planner = WeeklyPlannerService(db_session)
    plan1 = asyncio.run(planner.generate_weekly_plan(user.id, week_start_date=date.today(), force_regenerate=True))
    assert len(plan1.days) == 7
    assert all(d.status == "planned" and d.outfit is not None for d in plan1.days)

    fps_week1 = [compute_outfit_fingerprint(d.outfit.clothing_items) for d in plan1.days]
    assert len(set(fps_week1)) == 7, "All 7 days must have completely distinct outfits"
    assert prior_fp not in fps_week1, "Weekly plan should avoid repeating yesterday's shown daily outfit when alternatives exist"

    # Regenerating the same week should stay diverse across all 7 days without exact outfit repeats
    plan1_regen = asyncio.run(planner.generate_weekly_plan(user.id, week_start_date=date.today(), force_regenerate=True))
    fps_week1_regen = [compute_outfit_fingerprint(d.outfit.clothing_items) for d in plan1_regen.days]
    assert len(set(fps_week1_regen)) == 7


def test_weekly_calendar_events_override_routine_and_fallback_when_empty(db_session):
    """
    Calendar events stored in DB must drive that day's weekly occasion (even without Google OAuth),
    while days with no calendar event fall back to the user's daily routine.
    """
    user = _create_user(db_session, "weekly_cal_fallback")
    items = _add_rich_wardrobe(db_session, user.id)
    monday = date.today() - timedelta(days=date.today().weekday())
    next_week = monday + timedelta(days=7)

    # Routine defaults ALL days to Everyday, EXCEPT Wednesday Gym
    pref = UserPreference(
        user_id=user.id,
        weekly_routine=[
            {"day": "Monday", "activity": "Rest", "dress_code": "casual"},
            {"day": "Tuesday", "activity": "Rest", "dress_code": "casual"},
            {"day": "Wednesday", "activity": "Rest", "dress_code": "casual"},
            {"day": "Thursday", "activity": "Rest", "dress_code": "casual"},
            {"day": "Friday", "activity": "Rest", "dress_code": "casual"},
            {"day": "Saturday", "activity": "Rest", "dress_code": "casual"},
            {"day": "Sunday", "activity": "Rest", "dress_code": "casual"},
        ],
    )
    # Local CalendarEvent on Monday = Gym Session (no Google Calendar connection!)
    ev_mon = CalendarEvent(
        id=uuid.uuid4(),
        user_id=user.id,
        title="Morning Gym Session",
        event_date=next_week,
        occasion="Gym",
        status="scheduled",
    )
    db_session.add_all([pref, ev_mon])
    db_session.commit()

    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, week_start_date=next_week, force_regenerate=True))
    assert len(plan.days) == 7

    mon_day = next(d for d in plan.days if d.plan_date == next_week)
    tue_day = next(d for d in plan.days if d.plan_date == next_week + timedelta(days=1))
    mon_ids = {ci.id for ci in mon_day.outfit.clothing_items}
    assert items["gym_top"].id in mon_ids, "Calendar event day must resolve from CalendarEvent even without Google OAuth"
    tue_ids = {ci.id for ci in tue_day.outfit.clothing_items}
    assert items["gym_top"].id not in tue_ids, "Day without calendar event must fall back to daily routine"


def test_weekly_repeats_pants_and_shoes_while_keeping_shirts_strictly_unique(db_session):
    """
    With 7 multi-occasion shirts/tops but only 2 trousers and 1 pair of sneakers,
    Level 3 must reuse pants and footwear while keeping ALL 7 shirts strictly unique.
    """
    user = _create_user(db_session, "weekly_shirt_strict")
    shirts = [
        _make_item(
            user.id,
            f"Multi-Occasion Shirt {i}",
            "Tops",
            "Shirt" if i % 2 == 0 else "Polo",
            ["White", "Blue", "Olive", "Grey", "Navy", "Beige", "Black"][i],
            "Everyday",
            ["Everyday", "Office", "Casual Outing", "College", "Date Night"],
            0.55,
        )
        for i in range(7)
    ]
    pants = [
        _make_item(user.id, "Charcoal Trousers", "Bottoms", "Trousers", "Charcoal", "Everyday", ["Everyday", "Office", "Casual Outing", "College"], 0.60),
        _make_item(user.id, "Navy Chinos", "Bottoms", "Chinos", "Navy", "Everyday", ["Everyday", "Office", "Casual Outing", "College"], 0.55),
    ]
    shoe = _make_item(user.id, "Clean Sneakers", "Footwear", "Sneakers", "White", "Everyday", ["Everyday", "Office", "Casual Outing", "College"], 0.45)

    pref = UserPreference(
        user_id=user.id,
        weekly_routine=[
            {"day": "Monday", "activity": "Office", "dress_code": "smart_casual"},
            {"day": "Tuesday", "activity": "Casual Outing", "dress_code": "casual"},
            {"day": "Wednesday", "activity": "College", "dress_code": "casual"},
            {"day": "Thursday", "activity": "Office", "dress_code": "smart_casual"},
            {"day": "Friday", "activity": "Casual Outing", "dress_code": "casual"},
            {"day": "Saturday", "activity": "Rest", "dress_code": "casual"},
            {"day": "Sunday", "activity": "Rest", "dress_code": "casual"},
        ],
    )
    db_session.add_all(shirts + pants + [shoe, pref])
    db_session.commit()

    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, force_regenerate=True))
    assert len(plan.days) == 7

    used_shirt_ids = []
    for d in plan.days:
        assert d.status == "planned" and d.outfit is not None
        day_shirts = [ci.id for ci in d.outfit.clothing_items if ci.category == "Tops"]
        assert len(day_shirts) == 1
        used_shirt_ids.append(day_shirts[0])

    assert len(set(used_shirt_ids)) == 7, f"All 7 days must use strictly unique shirts; got {used_shirt_ids}"


def test_limited_shirts_alternate_days_and_today_cloth_excluded_tomorrow(db_session):
    """
    When wardrobe has fewer shirts than days (3 shirts total), weekly plan must schedule
    them on alternating days (never consecutive today -> tomorrow), and DailyFit must not
    repeat today's shirt for tomorrow when alternatives exist.
    """
    user = _create_user(db_session, "alt_days_tomorrow")
    t1 = _make_item(user.id, "White Shirt", "Tops", "Shirt", "White", "Everyday", ["Everyday", "Casual Outing"], 0.40)
    t2 = _make_item(user.id, "Blue Polo", "Tops", "Polo", "Blue", "Everyday", ["Everyday", "Casual Outing"], 0.40)
    t3 = _make_item(user.id, "Olive Shirt", "Tops", "Shirt", "Olive", "Everyday", ["Everyday", "Casual Outing"], 0.40)
    bots = [
        _make_item(user.id, "Navy Chinos", "Bottoms", "Chinos", "Navy", "Everyday", ["Everyday", "Casual Outing"], 0.45),
        _make_item(user.id, "Grey Trousers", "Bottoms", "Trousers", "Grey", "Everyday", ["Everyday", "Casual Outing"], 0.45),
        _make_item(user.id, "Khaki Chinos", "Bottoms", "Chinos", "Khaki", "Everyday", ["Everyday", "Casual Outing"], 0.45),
    ]
    shoe = _make_item(user.id, "White Sneakers", "Footwear", "Sneakers", "White", "Everyday", ["Everyday", "Casual Outing"], 0.35)
    db_session.add_all([t1, t2, t3] + bots + [shoe])
    db_session.commit()

    # Daily today -> tomorrow guard
    svc = RecommendationService(db_session)
    today = date.today()
    tomorrow = today + timedelta(days=1)
    rec_today = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", target_date=today, limit=1, force_regenerate=True))
    today_tops = {c.id for c in rec_today[0].outfit.clothing_items if c.category == "Tops"}
    assert len(today_tops) == 1

    rec_tomorrow = asyncio.run(svc.generate_recommendations(user_id=user.id, occasion="Everyday", target_date=tomorrow, limit=1, force_regenerate=True))
    tomorrow_tops = {c.id for c in rec_tomorrow[0].outfit.clothing_items if c.category == "Tops"}
    assert today_tops.isdisjoint(tomorrow_tops), "Today's shirt must not be recommended tomorrow when alternatives exist"

    # Weekly alternating days with only 3 shirts
    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, week_start_date=tomorrow + timedelta(days=7), force_regenerate=True))
    assert len(plan.days) == 7
    day_shirts = [
        next(c.id for c in d.outfit.clothing_items if c.category == "Tops")
        for d in plan.days
    ]
    for i in range(len(day_shirts) - 1):
        assert day_shirts[i] != day_shirts[i + 1], f"Consecutive shirt repeat on day {i} and {i+1}: {day_shirts}"


def test_weekly_smart_casual_office_and_baggy_jeans_classification(db_session):
    """
    Verify Smart Casual / Business Casual / Work-Casual weekdays never reject normal
    office shirts (formality 0.64-0.77), and garments named '...BaggyFitJeans' classify as
    primary_bottom rather than accessory ('bag' substring regression).
    """
    from app.services.rotation_policy_service import classify_rotation_role

    baggy_jeans = _make_item(uuid.uuid4(), "SmokeGreyBaggyFitJeans", "Jeans", "Jeans", "Grey", "Everyday", ["Everyday", "Casual Outing"], 0.38)
    assert classify_rotation_role(baggy_jeans) == "primary_bottom"

    user = _create_user(db_session, "weekly_smart_cas_fix")
    shirts = [
        _make_item(user.id, f"Office Multi Shirt {i}", "Tops", "Shirts", ["White", "Blue", "Brown", "Black", "Beige", "Orange", "Peach"][i], "Casual", ["Everyday", "Office", "Business Meeting", "Casual Outing"], 0.64 + (i % 2) * 0.13)
        for i in range(7)
    ]
    pants = [
        _make_item(user.id, "Brown Formal Trousers", "Bottoms", "Trousers", "Brown", "Office", ["Office", "Business Meeting", "Everyday", "Casual Outing"], 0.77),
        _make_item(user.id, "Grey Khaki Trousers", "Bottoms", "Trousers", "Grey", "Office", ["Office", "Business Meeting", "Everyday", "Casual Outing"], 0.77),
        _make_item(user.id, "White Formal Pants", "Bottoms", "Trousers", "Grey", "Office", ["Office", "Business Meeting", "Everyday", "Casual Outing"], 0.77),
        _make_item(user.id, "SmokeGreyBaggyFitJeans", "Jeans", "Jeans", "Grey", "Everyday", ["Everyday", "Casual Outing"], 0.38),
    ]
    shoes = [
        _make_item(user.id, "Brown Formal Shoes", "Footwear", "Formal Shoes", "Brown", "Business Meeting", ["Office", "Business Meeting", "Formal Event"], 0.83),
        _make_item(user.id, "Brown Casual Shoes", "Footwear", "Casual Shoes", "Brown", "Everyday", ["Everyday", "Casual Outing"], 0.32),
    ]
    pref = UserPreference(
        user_id=user.id,
        weekly_routine=[
            {"day": "Monday", "activity": "Work", "dress_code": "Smart Casual"},
            {"day": "Tuesday", "activity": "Work", "dress_code": "Business Casual"},
            {"day": "Wednesday", "activity": "Work", "dress_code": "Smart Casual"},
            {"day": "Thursday", "activity": "Work", "dress_code": "Smart Casual"},
            {"day": "Friday", "activity": "Work", "dress_code": "Casual"},
            {"day": "Saturday", "activity": "Outing", "dress_code": "Casual"},
            {"day": "Sunday", "activity": "Rest", "dress_code": "Casual"},
        ],
    )
    db_session.add_all(shirts + pants + shoes + [pref])
    db_session.commit()

    planner = WeeklyPlannerService(db_session)
    plan = asyncio.run(planner.generate_weekly_plan(user.id, force_regenerate=True))
    assert len(plan.days) == 7
    shirt_ids = []
    for d in sorted(plan.days, key=lambda x: x.plan_date):
        assert d.status == "planned"
        tops = [c.id for c in d.outfit.clothing_items if classify_rotation_role(c) in ("primary_top", "one_piece")]
        assert len(tops) == 1
        shirt_ids.append(tops[0])
    assert len(set(shirt_ids)) == 7, f"All 7 Work/Outing/Rest days must use 7 unique shirts; got {shirt_ids}"




