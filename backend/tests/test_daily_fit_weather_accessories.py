"""
Fast unit tests for Daily Fit weather essentials (umbrella, raincoat, sweater, sunglasses, cap),
accessory pairings (watch, chain, bag), wardrobe-first lookup vs direct suggestions,
WardrobeGapService preloaded/empty cache key, WeatherService sync cache, and
RecommendationService legacy cache / Weekly Plan Daily Fit enrichment.
"""

import time
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app.repositories.suggestion_cache_repository import SuggestionCacheRepository
from app.services.daily_suggestions_service import (
    DailySuggestionsService,
    _classify_item_type_and_role,
)
from app.services.extratrees_ranker_service import _map_article_type
from app.services.recommendation_service import (
    RecommendationService,
    _build_readonly_outfit_dto,
    _build_readonly_recommendation_dto,
)
from app.services.wardrobe_gap_service import WardrobeGapService
from app.services.weather_service import (
    WeatherService,
    _mem_geo_cache,
    _mem_stale_weather_cache,
    _mem_weather_cache,
)


def _mk_clothing(user_id: uuid.UUID, **kw):
    base = dict(
        id=uuid.uuid4(),
        user_id=user_id,
        name="Wardrobe Item",
        category="Tops",
        subcategory=None,
        article_type="T-Shirt",
        color="black",
        primary_color="black",
        occasion="Casual Daily",
        suitable_occasions=["Casual Daily"],
        season="All-Season",
        style="casual",
        style_tags=["casual"],
        image_url="uploads/item.jpg",
        review_required=False,
        processing_status="completed",
        laundry_status="clean",
        gender=None,
        brand=None,
        material=None,
        pattern=None,
        neck_type=None,
        sleeve_length=None,
        formality=0.4,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_import_and_article_type_mapping():
    uid = uuid.uuid4()
    shirt = _mk_clothing(uid, category="Tops", article_type="Shirt", name="Oxford Shirt")
    assert _map_article_type(shirt) != "Unknown"

    watch = _mk_clothing(uid, category="Accessories", article_type="Watch", name="Steel Watch")
    chain = _mk_clothing(uid, category="Accessories", article_type="Chain", name="Silver Chain")
    bag = _mk_clothing(uid, category="Accessories", article_type="Bag", name="Tote Bag")
    umbrella = _mk_clothing(uid, category="Accessories", article_type="Umbrella", name="Compact Umbrella")
    assert _classify_item_type_and_role(watch)[0] == "Watches"
    assert _classify_item_type_and_role(chain)[0] == "Chains"
    assert _classify_item_type_and_role(bag)[0] == "Bags"
    assert _classify_item_type_and_role(umbrella)[0] == "Umbrellas"


def test_weather_essentials_rainy_checks_wardrobe_first_then_direct():
    svc = DailySuggestionsService(MagicMock())
    uid = uuid.uuid4()
    top = _mk_clothing(uid, name="White Tee", category="Tops", article_type="T-Shirt", color="white", primary_color="white")
    bottom = _mk_clothing(uid, name="Blue Jeans", category="Bottoms", article_type="Jeans", color="blue", primary_color="blue")
    owned_umbrella = _mk_clothing(
        uid,
        name="Compact Black Umbrella",
        category="Accessories",
        article_type="Umbrella",
        image_url="uploads/umbrella.jpg",
    )

    rain_weather = {
        "available": True,
        "temp": 19.0,
        "feels_like": 18.0,
        "rain_probability": 82,
        "precipitation": 3.8,
        "condition": "Light Rain",
        "wind_speed": 10.0,
        "humidity": 86,
    }

    with_owned = svc.generate_weather_essentials(rain_weather, [top, bottom, owned_umbrella], [top, bottom])
    titles_owned = {x["type"]: x for x in with_owned}
    assert titles_owned["umbrella"]["is_owned"] is True
    assert titles_owned["umbrella"]["clothing_id"] == str(owned_umbrella.id)
    assert titles_owned["umbrella"]["image_url"] == "uploads/umbrella.jpg"
    assert titles_owned["raincoat"]["is_owned"] is False
    assert titles_owned["raincoat"]["clothing_id"] is None
    assert all(x["type"] != "sunglasses" for x in with_owned)

    direct_only = svc.generate_weather_essentials(rain_weather, [top, bottom], [top, bottom])
    titles_direct = {x["type"]: x for x in direct_only}
    assert titles_direct["umbrella"]["is_owned"] is False
    assert titles_direct["umbrella"]["clothing_id"] is None
    assert titles_direct["raincoat"]["is_owned"] is False
    assert titles_direct["raincoat"]["clothing_id"] is None


def test_weather_essentials_cold_sunny_and_unavailable():
    svc = DailySuggestionsService(MagicMock())
    uid = uuid.uuid4()
    top = _mk_clothing(uid, name="Cotton Shirt", category="Tops", article_type="Shirt")
    bottom = _mk_clothing(uid, name="Chinos", category="Bottoms", article_type="Trousers")
    sweater = _mk_clothing(uid, name="Merino Crew Sweater", category="Tops", article_type="Sweater", image_url="uploads/sweater.jpg")

    cold_weather = {
        "available": True,
        "temp": 12.0,
        "feels_like": 10.0,
        "rain_probability": 10,
        "precipitation": 0.0,
        "condition": "Cloudy",
        "wind_speed": 21.0,
        "humidity": 55,
    }
    cold_res = svc.generate_weather_essentials(cold_weather, [top, bottom, sweater], [top, bottom])
    assert any(x["is_owned"] is True and x["clothing_id"] == str(sweater.id) for x in cold_res)
    assert all(x["type"] != "sunglasses" for x in cold_res)

    hot_sunny = {
        "available": True,
        "temp": 34.0,
        "feels_like": 36.0,
        "rain_probability": 0,
        "precipitation": 0.0,
        "condition": "Sunny",
        "wind_speed": 5.0,
        "humidity": 75,
        "uv_index": 8,
    }
    sunny_res = svc.generate_weather_essentials(hot_sunny, [top, bottom], [top, bottom])
    types_sunny = {x["type"] for x in sunny_res}
    assert "sunglasses" in types_sunny
    assert "sun_hat" in types_sunny

    assert svc.generate_weather_essentials(None, [top, bottom], [top, bottom]) == []
    assert svc.generate_weather_essentials({"available": False}, [top, bottom], [top, bottom]) == []


def test_complements_prioritize_watch_chain_bag_with_wardrobe_first_and_direct_fallback():
    svc = DailySuggestionsService(MagicMock())
    uid = uuid.uuid4()
    top = _mk_clothing(uid, name="Navy Shirt", category="Tops", article_type="Shirt", color="navy", primary_color="navy")
    bottom = _mk_clothing(uid, name="Beige Chinos", category="Bottoms", article_type="Trousers", color="beige", primary_color="beige")
    watch = _mk_clothing(uid, name="Silver Steel Watch", category="Accessories", article_type="Watch", color="silver", primary_color="silver", image_url="uploads/watch.jpg")
    chain = _mk_clothing(uid, name="Minimal Silver Chain", category="Accessories", article_type="Chain", color="silver", primary_color="silver", image_url="uploads/chain.jpg")
    bag = _mk_clothing(uid, name="Black Leather Tote", category="Accessories", article_type="Bag", color="black", primary_color="black", image_url="uploads/bag.jpg")

    res_owned = svc.recommend_complements(
        outfit_items=[top, bottom],
        user_wardrobe=[top, bottom, watch, chain, bag],
        user=None,
        user_pref=None,
        target_occasion="Office",
        weather={"available": True, "temp": 22.0, "condition": "Clear"},
    )
    owned_by_type = {c["article_type"]: c for c in res_owned["items"]}
    assert owned_by_type["Watches"]["is_owned"] is True
    assert owned_by_type["Watches"]["clothing_id"] == str(watch.id)
    assert owned_by_type["Chains"]["is_owned"] is True
    assert owned_by_type["Chains"]["clothing_id"] == str(chain.id)
    assert owned_by_type["Bags"]["is_owned"] is True
    assert owned_by_type["Bags"]["clothing_id"] == str(bag.id)

    res_direct = svc.recommend_complements(
        outfit_items=[top, bottom],
        user_wardrobe=[top, bottom],
        user=None,
        user_pref=None,
        target_occasion="Office",
        weather={"available": True, "temp": 22.0, "condition": "Clear"},
    )
    direct_by_type = {c["article_type"]: c for c in res_direct["items"]}
    for required_type in ("Watches", "Chains", "Bags"):
        assert required_type in direct_by_type
        assert direct_by_type[required_type]["is_owned"] is False
        assert direct_by_type[required_type]["clothing_id"] is None
        assert direct_by_type[required_type]["image_url"] is None


def test_weather_service_sync_cache_matches_city_only():
    ws = WeatherService()
    _mem_geo_cache["mumbai"] = (19.08, 72.88, "Mumbai", "IN")
    _mem_weather_cache["19.08:72.88"] = (
        time.time(),
        {"city": "Mumbai", "temp": 29.0, "condition": "Light Rain", "rain_probability": 75},
    )
    try:
        hit = ws.get_cached_weather_sync("Mumbai")
        assert hit is not None
        assert hit["city"] == "Mumbai"
        assert hit["rain_probability"] == 75
        assert ws.get_cached_weather_sync("Reykjavik") is None
        assert ws.get_cached_weather_sync(None) is None
    finally:
        _mem_geo_cache.pop("mumbai", None)
        _mem_weather_cache.pop("19.08:72.88", None)
        _mem_stale_weather_cache.pop("19.08:72.88", None)


def test_wardrobe_gap_service_preloaded_empty_cache_hit():
    mock_db = MagicMock()
    svc = WardrobeGapService(mock_db)
    uid = uuid.uuid4()
    WardrobeGapService._CACHE.pop(str(uid), None)

    first = svc.analyze_wardrobe(uid, preloaded_items=[])
    second = svc.analyze_wardrobe(uid, preloaded_items=[])
    assert first["total_items"] == 0
    assert second is first
    mock_db.query.assert_not_called()


def test_suggestion_cache_v2_flag_and_legacy_hydration_enrichment():
    uid = uuid.uuid4()
    top = _mk_clothing(uid, name="Olive Shirt", category="Tops", article_type="Shirt", color="olive", primary_color="olive")
    bottom = _mk_clothing(uid, name="Black Trousers", category="Bottoms", article_type="Trousers", color="black", primary_color="black")
    outfit = _build_readonly_outfit_dto(
        outfit_id=uuid.uuid4(),
        user_id=uid,
        name="Office Fit",
        description="",
        occasion="Office",
        season="All-Season",
        items=[top, bottom],
    )
    rec = _build_readonly_recommendation_dto(
        rec_id=uuid.uuid4(),
        user_id=uid,
        outfit=outfit,
        occasion="Office",
        temperature=16.0,
        feels_like_temperature=15.0,
        weather_condition="Light Rain",
        rain_probability=70.0,
    )
    payload = SuggestionCacheRepository.serialize_recommendation_payload(rec, [top, bottom])
    assert payload["suggestions_version"] == 2

    # Legacy cached payload without suggestions_version should trigger _enrich_cached_recommendation
    svc = RecommendationService.__new__(RecommendationService)
    svc.db = MagicMock()
    svc.wardrobe_repo = MagicMock()
    svc.wardrobe_repo.list_for_user.return_value = [top, bottom]
    svc.user_repo = MagicMock()
    svc.user_repo.get_preferences.return_value = SimpleNamespace(location="Mumbai", city="Mumbai", style_preferences=[])
    svc.user_repo.get_by_id.return_value = SimpleNamespace(id=uid, gender="male")

    mock_query = MagicMock()
    mock_query.options.return_value = mock_query
    mock_query.filter.return_value = mock_query
    mock_query.all.return_value = [top, bottom]
    svc.db.query.return_value = mock_query

    legacy_entry = {
        "id": str(uuid.uuid4()),
        "status": "active",
        "item_ids": [str(top.id), str(bottom.id)],
        "full_payload": {
            "recommendation_id": str(uuid.uuid4()),
            "outfit_id": str(uuid.uuid4()),
            "outfit_occasion": "Office",
            "status": "active",
            "temperature": 16.0,
            "feels_like_temperature": 15.0,
            "weather_condition": "Light Rain",
            "rain_probability": 70.0,
            "complements": [],
            "weather_suggestions": [],
            "wardrobe_gaps": [{"title": "Existing gap"}],
            "item_ids": [str(top.id), str(bottom.id)],
        },
    }

    with patch("app.services.wardrobe_gap_service.WardrobeGapService.analyze_wardrobe") as mock_gap:
        mock_gap.return_value = {"gaps": []}
        hydrated = svc._hydrate_from_cached_entry(legacy_entry, uid, "Office")

    assert hydrated is not None
    comp_types = {c["article_type"] for c in hydrated.complements}
    assert {"Watches", "Chains", "Bags"}.issubset(comp_types)
    weather_types = {w["type"] for w in hydrated.weather_suggestions}
    assert "umbrella" in weather_types
    assert "raincoat" in weather_types
