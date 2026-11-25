"""
Comprehensive Automated Test Suite for TailorBird's 3-Ranker ML Architecture
and Expanded Daily Suggestions Pipeline.

Covers Section 11 Requirements:
1. Model Loading & Caching (Outfit, Complement, Product rankers; missing/invalid safety; no legacy models)
2. Outfit Recommendations & Validation (complete outfit mandatory, ML + fallback, accessory-only rejection,
   cross-user isolation, missing clothing empty state)
3. Complementary Recommendations (owned items vs missing alerts, perfume contextual product, ML fallback)
4. Weather Essentials (rain -> umbrella alert / owned umbrella, sunny -> sunglasses, API failure resilience)
5. Product Discovery (Product Ranker scoring, honest unavailable state, zero fabricated products)
6. Response Schema Compatibility (`RecommendationResponse`)
"""

import asyncio
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.orm import Session

from app.ai.model_manager import model_manager
from app.models.clothing import Clothing
from app.models.outfit import Outfit
from app.models.recommendation import Recommendation
from app.models.user_preference import UserPreference
from app.schemas.recommendation import RecommendationResponse
from app.services.daily_suggestions_service import DailySuggestionsService
from app.services.recommendation_ml_service import (
    COMPLEMENT_FEATURES,
    OUTFIT_FEATURES,
    PRODUCT_FEATURES,
    RecommendationMLService,
    recommendation_ml_service,
)
from app.services.recommendation_service import RecommendationService, classify_garment
from app.services.shopping.product_provider import BlockedProvider, ProductResult, ProductSearchRequest
from app.services.shopping.shopping_service import ProductRankingService


# =========================================================================
# 1. MODEL LOADING, VALIDATION & CACHING TESTS
# =========================================================================

def test_all_three_new_models_load_and_cache():
    status = recommendation_ml_service.get_all_models_status()
    assert status["taxonomy_loaded"] is True
    assert status["taxonomy_count"] == 142

    for kind, expected_feats in [
        ("outfit", OUTFIT_FEATURES),
        ("complement", COMPLEMENT_FEATURES),
        ("product", PRODUCT_FEATURES),
    ]:
        slot = recommendation_ml_service.rankers[kind]
        assert slot.is_loaded is True, f"{kind} ranker failed to load: {slot.last_error}"
        assert slot.pipeline is not None
        assert slot.features == expected_feats
        assert "recommendation_engine" in (slot.model_path or "")
        assert "artifacts" not in (slot.model_path or "")

    # Verify in-process caching (model_manager returns exact same cached pipeline instances)
    p1 = recommendation_ml_service.rankers["outfit"].pipeline
    p2 = model_manager.ml_service.rankers["outfit"].pipeline
    assert p1 is p2


def test_missing_or_invalid_model_files_handled_safely():
    with tempfile.TemporaryDirectory() as tmpdir:
        # Missing directory
        svc = RecommendationMLService(model_dir=os.path.join(tmpdir, "nonexistent"))
        assert svc.rankers["outfit"].is_loaded is False
        assert svc.rankers["complement"].is_loaded is False
        assert svc.rankers["product"].is_loaded is False
        assert svc.active_version == "deterministic_fallback"
        assert svc.predict_outfit_score({}) is None

        # Corrupt bundle file
        bad_file = Path(tmpdir) / "tailorbird_outfit_ranker.joblib"
        bad_file.write_text("not a joblib archive")
        svc2 = RecommendationMLService(model_dir=tmpdir)
        assert svc2.rankers["outfit"].is_loaded is False
        assert svc2.rankers["outfit"].last_error is not None


def test_legacy_recommendation_models_removed():
    assert not os.path.exists("artifacts/tailorbird_preference_model.joblib")
    assert not os.path.exists("artifacts/tailorbird_preference_model_v1.joblib")
    assert not os.path.exists("artifacts/recommendation")
    # Non-recommendation artifacts preserved
    assert os.path.exists("artifacts/best_model.pt")
    assert os.path.exists("artifacts/class_mappings.json")


# =========================================================================
# 2. OUTFIT VALIDATION & ACCESSORY CLASSIFICATION TESTS
# =========================================================================

def test_accessory_and_personal_care_classification():
    user_id = uuid.uuid4()
    umbrella = Clothing(id=uuid.uuid4(), user_id=user_id, name="Black Compact Umbrella", category="Accessories")
    perfume = Clothing(id=uuid.uuid4(), user_id=user_id, name="Woody Eau de Parfum", category="Perfume")
    watch = Clothing(id=uuid.uuid4(), user_id=user_id, name="Silver Analog Watch", category="Watches")
    shirt = Clothing(id=uuid.uuid4(), user_id=user_id, name="White Oxford Shirt", category="Tops", subcategory="Shirts")

    assert classify_garment(umbrella) == "accessory"
    assert classify_garment(perfume) == "accessory"
    assert classify_garment(watch) == "accessory"
    assert classify_garment(shirt) == "western_top"


def test_outfit_validation_rejects_invalid_and_cross_user_sets():
    mock_db = MagicMock(spec=Session)
    svc = RecommendationService(mock_db)
    user_a = uuid.uuid4()
    user_b = uuid.uuid4()

    top = Clothing(id=uuid.uuid4(), user_id=user_a, name="White Shirt", category="Tops", subcategory="Shirts", color="White")
    btm = Clothing(id=uuid.uuid4(), user_id=user_a, name="Navy Chinos", category="Bottoms", subcategory="Trousers", color="Navy")
    shoes = Clothing(id=uuid.uuid4(), user_id=user_a, name="Brown Loafers", category="Shoes", subcategory="Loafers", color="Brown")
    watch = Clothing(id=uuid.uuid4(), user_id=user_a, name="Leather Watch", category="Accessories", color="Brown")
    saree = Clothing(id=uuid.uuid4(), user_id=user_a, name="Silk Saree", category="Saree", color="Red")
    other_top = Clothing(id=uuid.uuid4(), user_id=user_b, name="Other User Shirt", category="Tops", color="Black")

    # Valid complete outfit
    ok, _ = svc._validate_complete_outfit([top, btm, shoes], user_a, "Everyday")
    assert ok is True

    # Accessory-only outfit rejected
    ok_acc, reason_acc = svc._validate_complete_outfit([watch], user_a, "Everyday")
    assert ok_acc is False
    assert "accessories" in reason_acc.lower()

    # Cross-user item rejected
    ok_cu, reason_cu = svc._validate_complete_outfit([other_top, btm], user_a, "Everyday")
    assert ok_cu is False
    assert "cross-user" in reason_cu.lower()

    # Duplicate item rejected
    ok_dup, _ = svc._validate_complete_outfit([top, top, btm], user_a, "Everyday")
    assert ok_dup is False

    # Saree + western bottom rejected
    ok_saree, _ = svc._validate_complete_outfit([saree, btm], user_a, "Wedding")
    assert ok_saree is False


def test_outfit_generation_with_ml_and_deterministic_fallback():
    """Verify full recommendation generation with ML ranker active AND when ML ranker fails/disabled."""
    user_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    common_item_fields = dict(user_id=user_id, occasion="Office", is_favorite=False, wear_count=0, created_at=now, updated_at=now)
    top = Clothing(id=uuid.uuid4(), name="White Oxford Shirt", category="Tops", subcategory="Shirts", color="White", **common_item_fields)
    btm = Clothing(id=uuid.uuid4(), name="Navy Tailored Trousers", category="Bottoms", subcategory="Trousers", color="Navy", **common_item_fields)
    shoe = Clothing(id=uuid.uuid4(), name="Brown Leather Loafers", category="Shoes", subcategory="Loafers", color="Brown", **common_item_fields)
    watch = Clothing(id=uuid.uuid4(), name="Silver Dress Watch", category="Watches", color="Silver", **common_item_fields)

    mock_db = MagicMock(spec=Session)
    svc = RecommendationService(mock_db)
    svc.user_repo = MagicMock()
    svc.user_repo.get_preferences.return_value = UserPreference(user_id=user_id, preferred_styles=["Smart casual"], preferred_colors=["Navy", "White"])
    svc.user_repo.get_or_create_learned_preferences.return_value = None
    svc.user_repo.get_by_id.return_value = None
    svc.wardrobe_repo = MagicMock()
    svc.wardrobe_repo.list_for_user.return_value = [top, btm, shoe, watch]
    svc.rec_repo = MagicMock()
    svc.rec_repo.list_history.return_value = []
    svc.rec_repo.create.side_effect = lambda **kw: Recommendation(id=uuid.uuid4(), created_at=now, **kw)
    svc.outfit_repo = MagicMock()
    svc.outfit_repo.create.side_effect = lambda **kw: Outfit(
        id=uuid.uuid4(),
        user_id=kw["user_id"],
        name=kw["name"],
        occasion=kw["occasion"],
        season=kw["season"],
        created_at=now,
        updated_at=now,
    )
    svc.calendar_repo = MagicMock()
    svc.calendar_repo.list_for_user.return_value = []
    svc.personalization_service = MagicMock()
    svc.personalization_service.score_candidate_personalization.return_value = (0.8, 0.8, {}, [])

    async def _run():
        with patch("app.services.recommendation_service.weather_service.get_current_weather", new=AsyncMock(return_value={
            "city": "Bengaluru", "temp": 29.0, "feels_like": 30.0, "humidity": 65,
            "rain_probability": 75, "wind_speed": 10.0, "condition": "Light Rain",
        })), patch("app.services.laundry_service.LaundryService.apply_lazy_returns"), \
             patch("app.services.laundry_service.LaundryService.get_settings", return_value=MagicMock()), \
             patch("app.services.laundry_service.LaundryService.is_available", return_value=(True, "clean", None)), \
             patch("app.repositories.laundry_repository.LaundryRepository.save_daily_recommendation"):

            # 1. ML Outfit & Complement Ranker active
            recs = await svc.generate_recommendations(user_id=user_id, occasion="Office", force_regenerate=True)
            assert len(recs) == 1
            rec = recs[0]
            assert rec.status == "active"
            assert rec.reasoning["ml_active"] is True
            assert "outfit-ranker" in rec.reasoning["ml_model_version"]
            # Primary outfit must contain clothing + footwear only (not the watch!)
            outfit_ids = {p.id for p in rec.outfit.clothing_items}
            assert top.id in outfit_ids and btm.id in outfit_ids and shoe.id in outfit_ids
            assert watch.id not in outfit_ids
            # Watch should appear as an owned complement!
            assert any(c["is_owned"] and c["clothing_id"] == str(watch.id) for c in rec.complements)
            # Rain probability 75% should produce an unowned umbrella alert!
            assert any(ws["type"] == "umbrella" and ws["is_owned"] is False for ws in rec.weather_suggestions)
            # Validate Pydantic serialization
            serialized = RecommendationResponse.model_validate(rec)
            assert serialized.status == "active"
            assert len(serialized.complements) > 0

            # 2. Simulate Outfit Ranker failure -> Layer 2 Deterministic Fallback must still succeed!
            with patch.object(recommendation_ml_service, "predict_outfit_score", side_effect=RuntimeError("Simulated failure")):
                recs_fb = await svc.generate_recommendations(user_id=user_id, occasion="Office", force_regenerate=True)
                assert len(recs_fb) == 1
                assert recs_fb[0].status == "active"
                assert recs_fb[0].reasoning["ml_active"] is False
                assert recs_fb[0].reasoning["ml_model_version"] == "deterministic_fallback"

    asyncio.run(_run())


def test_missing_bottom_produces_honest_empty_state_never_accessory_only():
    user_id = uuid.uuid4()
    top = Clothing(id=uuid.uuid4(), user_id=user_id, name="Blue Linen Shirt", category="Tops", subcategory="Shirts", color="Blue")
    watch = Clothing(id=uuid.uuid4(), user_id=user_id, name="Silver Watch", category="Watches", color="Silver")
    perfume = Clothing(id=uuid.uuid4(), user_id=user_id, name="Citrus Cologne", category="Perfume")

    mock_db = MagicMock(spec=Session)
    svc = RecommendationService(mock_db)
    svc.user_repo = MagicMock()
    svc.user_repo.get_preferences.return_value = None
    svc.user_repo.get_or_create_learned_preferences.return_value = None
    svc.wardrobe_repo = MagicMock()
    svc.wardrobe_repo.list_for_user.return_value = [top, watch, perfume]
    svc.rec_repo = MagicMock()
    svc.rec_repo.list_history.return_value = []
    svc.calendar_repo = MagicMock()
    svc.calendar_repo.list_for_user.return_value = []

    async def _run():
        with patch("app.services.recommendation_service.weather_service.get_current_weather", new=AsyncMock(side_effect=RuntimeError("Weather offline"))), \
             patch("app.services.laundry_service.LaundryService.apply_lazy_returns"), \
             patch("app.services.laundry_service.LaundryService.get_settings", return_value=MagicMock()), \
             patch("app.services.laundry_service.LaundryService.is_available", return_value=(True, "clean", None)), \
             patch("app.repositories.laundry_repository.LaundryRepository.save_daily_recommendation"):
            recs = await svc.generate_recommendations(user_id=user_id, occasion="Everyday", force_regenerate=True)
            assert len(recs) == 1
            empty = recs[0]
            assert empty.status == "no_items"
            assert empty.outfit is None
            assert "bottom" in empty.empty_reason["message"].lower()
            # Weather failure must produce empty weather_suggestions & honest unavailable status
            assert empty.weather_suggestions == []
            assert empty.weather_status["available"] is False

    asyncio.run(_run())


# =========================================================================
# 3. WEATHER & COMPLEMENT & PRODUCT RANKER TESTS
# =========================================================================

def test_weather_recognizes_owned_umbrella_and_handles_unavailable():
    mock_db = MagicMock(spec=Session)
    daily_sug = DailySuggestionsService(mock_db)
    user_id = uuid.uuid4()
    owned_umb = Clothing(id=uuid.uuid4(), user_id=user_id, name="Classic Navy Umbrella", category="Accessories", image_url="/static/umb.jpg")

    rain_weather = {"available": True, "temp": 20.0, "rain_probability": 80, "condition": "Light Rain", "wind_speed": 12.0}
    sug = daily_sug.generate_weather_essentials(rain_weather, [owned_umb], [])
    assert any(s["type"] == "umbrella" and s["is_owned"] is True and s["clothing_id"] == str(owned_umb.id) for s in sug)

    # Weather unavailable -> strictly empty, never fabricated
    assert daily_sug.generate_weather_essentials({"available": False}, [owned_umb], []) == []
    assert daily_sug.generate_weather_essentials(None, [owned_umb], []) == []


def test_complement_ranker_and_perfume_contextual_handling():
    mock_db = MagicMock(spec=Session)
    daily_sug = DailySuggestionsService(mock_db)
    user_id = uuid.uuid4()
    top = Clothing(id=uuid.uuid4(), user_id=user_id, name="White Shirt", category="Shirts", color="White")
    btm = Clothing(id=uuid.uuid4(), user_id=user_id, name="Navy Trousers", category="Trousers", color="Navy")

    res = daily_sug.recommend_complements(
        outfit_items=[top, btm],
        user_wardrobe=[top, btm],
        user=None,
        user_pref=None,
        target_occasion="Date Night",
        max_items=6,
    )
    assert res["ml_active"] is True
    assert len(res["items"]) > 0
    # Missing accessories clearly marked unowned, perfume marked contextual_product
    assert all(c["is_owned"] is False for c in res["items"])
    assert any(c["suggestion_type"] == "contextual_product" for c in res["items"])


def test_product_ranker_and_blocked_provider():
    prod1 = ProductResult(
        id="p1", title="Navy Wool Blazer", brand="BrandA", merchant="StoreA",
        price=4500.0, currency="INR", image_url="https://example.com/a.jpg",
        product_url="https://example.com/a", category="Blazers", color="Navy", style="Smart casual",
        gap_id="gap-0",
    )
    prod2 = ProductResult(
        id="p2", title="Neon Graphic Tee", brand="BrandB", merchant="StoreB",
        price=900.0, currency="INR", image_url="https://example.com/b.jpg",
        product_url="https://example.com/b", category="Tshirts", color="Yellow", style="Streetwear",
    )
    pref = UserPreference(
        user_id=uuid.uuid4(),
        preferred_styles=["Smart casual"],
        preferred_colors=["Navy"],
        preferred_fits={"avoided_colors": ["Yellow"], "budget_preference": "mid_range"},
    )
    ranked = ProductRankingService.rank_products([prod2, prod1], pref, [], target_occasion="work")
    assert ranked[0][1].id == "p1"
    assert ranked[0][2] == "product_ranker_ml"

    # Unconfigured provider strictly returns empty list
    bp = BlockedProvider()
    assert bp.search_products(ProductSearchRequest(query="blazer")) == []
    assert bp.get_status().is_live_configured is False


def test_cloudy_and_rainy_weather_never_suggests_sunglasses():
    mock_db = MagicMock(spec=Session)
    daily_sug = DailySuggestionsService(mock_db)
    user_id = uuid.uuid4()
    top = Clothing(id=uuid.uuid4(), user_id=user_id, name="White Shirt", category="Shirts", color="White")
    btm = Clothing(id=uuid.uuid4(), user_id=user_id, name="Navy Trousers", category="Trousers", color="Navy")
    shades = Clothing(id=uuid.uuid4(), user_id=user_id, name="Aviator Sunglasses", category="Accessories", color="Black")

    # Even with high UV (6.8) and 28°C, Cloudy / Rainy conditions must NOT suggest sunglasses
    cloudy_rainy = {
        "available": True,
        "temp": 28.0,
        "uv_index": 6.8,
        "rain_probability": 98,
        "condition": "Cloudy",
        "wind_speed": 10.0,
        "is_cloudy": True,
        "is_rainy": True,
        "is_sunny": False,
    }
    essentials = daily_sug.generate_weather_essentials(cloudy_rainy, [top, btm, shades], [top, btm])
    assert not any(e["type"] == "sunglasses" for e in essentials)
    assert any(e["type"] == "umbrella" for e in essentials)

    # Pure overcast cloudy without rain and high UV must still NOT suggest sunglasses
    cloudy_dry = {
        "available": True,
        "temp": 26.5,
        "uv_index": 6.5,
        "rain_probability": 10,
        "condition": "Cloudy",
        "wind_speed": 8.0,
        "is_cloudy": True,
        "is_sunny": False,
    }
    essentials_dry_cloud = daily_sug.generate_weather_essentials(cloudy_dry, [top, btm, shades], [top, btm])
    assert not any(e["type"] == "sunglasses" for e in essentials_dry_cloud)

    # Complements check on Cloudy day: unowned Sunglasses must be skipped
    comp_cloudy = daily_sug.recommend_complements(
        outfit_items=[top, btm],
        user_wardrobe=[top, btm],
        user=None,
        user_pref=None,
        target_occasion="Weekend Outing",
        max_items=8,
        weather=cloudy_dry,
    )
    assert not any(c["article_type"] == "Sunglasses" for c in comp_cloudy["items"])

    # Clear sunny day -> Sunglasses ARE suggested
    sunny_day = {
        "available": True,
        "temp": 30.0,
        "uv_index": 7.5,
        "rain_probability": 0,
        "condition": "Sunny",
        "wind_speed": 6.0,
        "is_cloudy": False,
        "is_sunny": True,
    }
    essentials_sunny = daily_sug.generate_weather_essentials(sunny_day, [top, btm, shades], [top, btm])
    assert any(e["type"] == "sunglasses" and e["is_owned"] is True for e in essentials_sunny)


def test_daily_suggestion_cache_and_weekly_planner_avoid_reanalysis():
    from datetime import date, timedelta
    from app.models.learned_preference import LearnedPreference
    from app.models.weekly_plan import WeeklyPlan
    from app.repositories.suggestion_cache_repository import SuggestionCacheRepository
    from app.services.weekly_planner_service import WeeklyPlannerService

    user_id = uuid.uuid4()
    now = datetime.now(timezone.utc)
    top = Clothing(id=uuid.uuid4(), user_id=user_id, name="Oxford Shirt", category="Tops", subcategory="Shirts", color="White", occasion="Office", is_favorite=False, wear_count=0, created_at=now, updated_at=now)
    btm = Clothing(id=uuid.uuid4(), user_id=user_id, name="Navy Trousers", category="Bottoms", subcategory="Trousers", color="Navy", occasion="Office", is_favorite=False, wear_count=0, created_at=now, updated_at=now)
    shoe = Clothing(id=uuid.uuid4(), user_id=user_id, name="Brown Loafers", category="Shoes", subcategory="Loafers", color="Brown", occasion="Office", is_favorite=False, wear_count=0, created_at=now, updated_at=now)

    # Stateful LearnedPreference JSONB backing store (simulates restricted DDL env seamlessly)
    pref_row = LearnedPreference(user_id=user_id, weather_scores={})

    def _query_side_effect(model, *args):
        q = MagicMock()
        if model == Clothing:
            q.filter.return_value.all.return_value = [top, btm, shoe]
            q.filter.return_value.order_by.return_value.all.return_value = [top, btm, shoe]
            q.filter.return_value.count.return_value = 3
        elif model == LearnedPreference:
            q.filter.return_value.first.return_value = pref_row
        else:
            q.filter.return_value.first.return_value = None
            q.filter.return_value.all.return_value = []
        return q

    mock_db = MagicMock(spec=Session)
    mock_db.query.side_effect = _query_side_effect

    with patch("app.repositories.suggestion_cache_repository.get_known_tables", return_value=set()):
        cache_repo = SuggestionCacheRepository(mock_db)
        rec_stub = MagicMock()
        rec_stub.id = uuid.uuid4()
        rec_stub.occasion = "Office"
        rec_stub.recommendation_score = 0.91
        rec_stub.status = "active"
        rec_stub.can_wear = True
        rec_stub.worn_status = "suggested"
        rec_stub.temperature = 25.0
        rec_stub.feels_like_temperature = 25.0
        rec_stub.humidity = 55.0
        rec_stub.weather_condition = "Cloudy"
        rec_stub.rain_probability = 40.0
        rec_stub._custom_reasoning = {"ml_active": True}
        rec_stub._custom_context = {"occasion": "Office", "reasons": ["Cached look."]}
        rec_stub._custom_reasons = ["Cached look."]
        rec_stub.empty_reason = None
        rec_stub.missing_slots = None
        rec_stub.missing_components = []
        rec_stub.filter_counts = None
        rec_stub.complements = [{"id": "c1", "name": "Leather Watch", "is_owned": False}]
        rec_stub.weather_suggestions = []
        rec_stub.wardrobe_gaps = []
        rec_stub.discover_products = []
        rec_stub.product_discovery_status = {"status": "unavailable"}
        rec_stub.weather_status = {"available": True, "city": "Bengaluru", "temp": 25.0}
        rec_stub.outfit = Outfit(id=uuid.uuid4(), user_id=user_id, name="Office Look", occasion="Office", season="All-Season", created_at=now, updated_at=now)

        today = date.today()
        cache_repo.save_daily_suggestion(
            user_id=user_id,
            suggestion_date=today,
            occasion="Office",
            wardrobe_fingerprint="fp-abc-123",
            recommendation_obj=rec_stub,
            outfit_items=[top, btm, shoe],
            weather_city="Bengaluru",
        )

        # Matching fingerprint -> instant hit
        hit = cache_repo.get_daily_suggestion(user_id, today, "Office", expected_fingerprint="fp-abc-123")
        assert hit is not None
        assert hit["full_payload"]["complements"][0]["name"] == "Leather Watch"

        # Changed wardrobe fingerprint -> cache miss triggers clean refresh
        miss = cache_repo.get_daily_suggestion(user_id, today, "Office", expected_fingerprint="fp-changed-999")
        assert miss is None

        # Explicit invalidation marks entry stale
        cache_repo.invalidate_user_caches(user_id)
        assert cache_repo.get_daily_suggestion(user_id, today, "Office", expected_fingerprint="fp-abc-123") is None

        # Weekly Planner: returns existing plan from DB without calling rec_service when fingerprint matches
        async def _check_planner():
            wps = WeeklyPlannerService(mock_db)
            start = today - timedelta(days=today.weekday())
            existing_wp = WeeklyPlan(
                id=uuid.uuid4(),
                user_id=user_id,
                week_start_date=start,
                week_end_date=start + timedelta(days=6),
                status="active",
                wardrobe_fingerprint="wp-fp-1",
            )
            wps.repo = MagicMock()
            wps.repo.get_by_week.return_value = existing_wp
            wps.rec_service = MagicMock()
            wps.rec_service.generate_recommendations = AsyncMock()

            with patch("app.services.weekly_planner_service.compute_wardrobe_fingerprint", return_value="wp-fp-1"):
                returned_plan = await wps.generate_weekly_plan(user_id=user_id, week_start_date=start, force_regenerate=False)
                assert returned_plan.id == existing_wp.id
                wps.rec_service.generate_recommendations.assert_not_called()

        asyncio.run(_check_planner())


def test_redis_rq_async_recommendation_and_weekly_dispatch():
    from app.services.job_service import JobService
    from app.jobs.recommendation_jobs import (
        process_daily_recommendation_job,
        process_weekly_plan_job,
        get_async_job_state,
    )

    mock_db = MagicMock(spec=Session)
    user_id = uuid.uuid4()
    fake_queue = MagicMock()

    with patch("app.services.job_service.get_known_tables", return_value=set()), \
         patch("app.services.job_service.settings.REDIS_ENABLED", True), \
         patch("app.services.job_service.get_rq_redis_client", return_value=MagicMock()), \
         patch.object(JobService, "_has_active_workers", return_value=True), \
         patch("app.services.job_service.Queue", return_value=fake_queue):

        js = JobService(mock_db)
        rec_job = js.enqueue_recommendation_job(user_id=user_id, request_params={"occasion": "Office", "city": "Bengaluru"})
        assert rec_job["queue_backend"] == "redis_rq"
        assert rec_job["status"] == "queued"

        wk_job = js.enqueue_weekly_plan_job(user_id=user_id, week_start_date="2026-11-23", force_regenerate=False)
        assert wk_job["queue_backend"] == "redis_rq"
        assert wk_job["status"] == "queued"
        assert fake_queue.enqueue.call_count == 2

    # Execute worker functions directly and verify completion state
    rec_mock = MagicMock()
    rec_mock.id = uuid.uuid4()
    rec_mock.occasion = "Office"
    rec_mock.status = "active"

    wp_mock = MagicMock()
    wp_mock.id = uuid.uuid4()
    wp_mock.week_start_date = datetime(2026, 11, 23, tzinfo=timezone.utc).date()
    wp_mock.days = [MagicMock()]

    with patch("app.jobs.recommendation_jobs.get_known_tables", return_value=set()), \
         patch("app.jobs.recommendation_jobs.get_redis_client", return_value=None), \
         patch("app.services.recommendation_service.RecommendationService.generate_recommendations", new=AsyncMock(return_value=[rec_mock])), \
         patch("app.services.weekly_planner_service.WeeklyPlannerService.generate_weekly_plan", new=AsyncMock(return_value=wp_mock)):

        r_out = process_daily_recommendation_job("job-rec-1", str(user_id), {"occasion": "Office"}, db=mock_db)
        assert r_out["recommendation_id"] == str(rec_mock.id)
        assert get_async_job_state("job-rec-1")["status"] == "completed"

        w_out = process_weekly_plan_job("job-wk-1", str(user_id), "2026-11-23", False, db=mock_db)
        assert w_out["plan_id"] == str(wp_mock.id)
        assert get_async_job_state("job-wk-1")["status"] == "completed"


def test_calendar_rag_sentiment_drives_occasion_and_defaults_when_empty():
    from app.models.calendar_event import CalendarEvent
    from app.services.calendar_sentiment_service import CalendarSentimentService

    mock_db = MagicMock(spec=Session)
    mock_llm = MagicMock()
    mock_llm.provider_name = "groq"
    mock_llm.generate.return_value = json.dumps({
        "occasion": "Business Meeting",
        "sentiment": "professional",
        "dress_code": "formal",
        "formality": 0.88,
        "palette_hint": "Navy and crisp white",
        "rationale": "Executive board presentation calls for sharp structured tailoring.",
    })

    svc = CalendarSentimentService(mock_db, llm_provider=mock_llm)
    svc.vector_repo = MagicMock()
    svc.vector_repo.search_similar_chunks.return_value = [
        {"citation": "[TailorBird — Executive Tailoring]", "content": "Structured blazers anchor high-stakes meetings."}
    ]

    # 1. With calendar plan -> uses RAG + LLM sentiment to recommend occasional clothing
    ev = CalendarEvent(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        title="Q4 Executive Client Presentation",
        notes="Boardroom keynote",
        status="scheduled",
    )
    res_with_plan = svc.analyze_day_events([ev])
    assert res_with_plan["has_calendar_plan"] is True
    assert res_with_plan["occasion"] == "Business Meeting"
    assert res_with_plan["sentiment"] == "professional"
    assert res_with_plan["dress_code"] == "formal"
    assert res_with_plan["citation"] == "[TailorBird — Executive Tailoring]"
    mock_llm.generate.assert_called_once()

    # 2. Without calendar plan -> goes cleanly with default without calling LLM
    mock_llm.generate.reset_mock()
    res_no_plan = svc.analyze_day_events([])
    assert res_no_plan["has_calendar_plan"] is False
    assert res_no_plan["occasion"] is None
    assert res_no_plan["provider"] == "default"
    mock_llm.generate.assert_not_called()


def test_weekly_planner_db_first_fetch_else_recommend_and_save():
    from datetime import date, timedelta
    from app.models.weekly_plan import WeeklyPlan, WeeklyPlanDay
    from app.services.weekly_planner_service import WeeklyPlannerService

    mock_db = MagicMock(spec=Session)
    user_id = uuid.uuid4()
    wps = WeeklyPlannerService(mock_db)
    start = date.today() - timedelta(days=date.today().weekday())

    # 1. DB weekly table already has data -> fetch directly from DB without recommending
    existing = WeeklyPlan(id=uuid.uuid4(), user_id=user_id, week_start_date=start, week_end_date=start + timedelta(days=6))
    existing.days = [WeeklyPlanDay(id=uuid.uuid4(), weekly_plan_id=existing.id, plan_date=start, status="planned")]
    wps.repo = MagicMock()
    wps.repo.get_by_week.return_value = existing

    async def _run():
        with patch.object(wps, "generate_weekly_plan", new=AsyncMock()) as gen_spy:
            fetched = await wps.get_or_generate_plan(user_id=user_id, week_start_date=start)
            assert fetched.id == existing.id
            gen_spy.assert_not_called()

        # 2. DB weekly table empty -> generates plan and persists via generate_weekly_plan
        wps.repo.get_by_week.return_value = None
        generated_stub = WeeklyPlan(id=uuid.uuid4(), user_id=user_id, week_start_date=start, week_end_date=start + timedelta(days=6))
        with patch.object(wps, "generate_weekly_plan", new=AsyncMock(return_value=generated_stub)) as gen_spy2:
            created = await wps.get_or_generate_plan(user_id=user_id, week_start_date=start)
            assert created.id == generated_stub.id
            gen_spy2.assert_awaited_once()

    asyncio.run(_run())
