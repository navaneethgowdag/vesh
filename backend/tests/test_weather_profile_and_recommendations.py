"""
15 Controlled Weather Regression Tests for DailyWeatherProfile, ExtraTrees adapter,
and RecommendationEngine weather integration.
"""

from datetime import date
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.services.weather_profile_service import (
    DailyWeatherProfile,
    build_daily_weather_profile,
    classify_thermal_band,
    normalize_rain_probability,
)
from app.services.extratrees_ranker_service import ExtraTreesRankerService


def _make_hourly_day(target: date, hours_spec: list[dict], condition: str = "Partly Cloudy") -> dict:
    iso = target.isoformat()
    return {
        "available": True,
        "condition": condition,
        "hourly_by_date": {iso: hours_spec},
    }


def _hour(h: int, temp: float, feels: float | None = None, rain_prob: int = 0, precip: float = 0.0,
          humidity: int = 50, wind: float = 10.0, gusts: float = 15.0, uv: float = 2.0, code: int = 2) -> dict:
    return {
        "hour": h,
        "temperature_2m": temp,
        "apparent_temperature": feels if feels is not None else temp,
        "precipitation_probability": rain_prob,
        "precipitation": precip,
        "relative_humidity_2m": humidity,
        "wind_speed_10m": wind,
        "wind_gusts_10m": gusts,
        "uv_index": uv,
        "weather_code": code,
    }


# 1. Cloudy, 20-28C, 10% rain probability -> Mild/Warm, NO umbrella, NO heavy layers
def test_01_cloudy_mild_low_rain_no_umbrella():
    today = date(2026, 12, 17)
    hours = [_hour(h, 20 + (h - 6) * 0.5, rain_prob=10, code=3) for h in range(6, 23)]
    data = _make_hourly_day(today, hours, condition="Overcast")
    p = build_daily_weather_profile(data, target_date=today)
    assert p.available is True
    assert p.forecast_resolution == "hourly"
    assert p.max_rain_probability == 10
    assert p.umbrella_action == "none"
    assert p.rainwear_action == "none"
    assert p.needs_warm_outerwear is False


# 2. Sunny morning (09-12) + 80% evening rain (18-21) -> Umbrella recommended
def test_02_sunny_morning_evening_rain_recommends_umbrella():
    today = date(2026, 12, 17)
    hours = [
        _hour(h, 25.0, rain_prob=(80 if 18 <= h <= 21 else 5), precip=(1.8 if 18 <= h <= 21 else 0.0),
              uv=(6.5 if 10 <= h <= 14 else 0.5), code=(61 if 18 <= h <= 21 else 0))
        for h in range(6, 23)
    ]
    data = _make_hourly_day(today, hours, condition="Clear")
    p = build_daily_weather_profile(data, target_date=today)
    assert p.umbrella_action == "recommended"
    assert 18 in p.rainy_hours
    assert any("later in the day" in e for e in p.explanations)


# 3. 2 AM 90% rain only, 06:00-22:00 dry 10% -> No daytime umbrella
def test_03_overnight_2am_rain_ignored_for_daytime():
    today = date(2026, 12, 17)
    hours = [_hour(2, 19.0, rain_prob=90, precip=5.0, code=65)]
    hours += [_hour(h, 24.0, rain_prob=10, precip=0.0, code=1) for h in range(6, 23)]
    data = _make_hourly_day(today, hours, condition="Partly Cloudy")
    p = build_daily_weather_profile(data, target_date=today, activity_window=(6, 22))
    assert p.max_rain_probability == 10
    assert p.umbrella_action == "none"
    assert p.active_precipitation is False


# 4. 16C morning -> 31C afternoon -> 19C evening swing -> needs_removable_layer True
def test_04_cool_to_hot_swing_needs_removable_layer():
    today = date(2026, 12, 17)
    hours = [
        _hour(8, 16.0),
        _hour(14, 31.0),
        _hour(20, 19.0),
    ]
    data = _make_hourly_day(today, hours, condition="Clear")
    p = build_daily_weather_profile(data, target_date=today)
    assert p.min_feels_like == 16.0
    assert p.max_feels_like == 31.0
    assert p.temp_variation == 15.0
    assert p.needs_removable_layer is True


# 5. 29C -> 38C all-hot swing -> NO removable layer, avoid_heavy_layers True
def test_05_all_hot_swing_no_removable_layer():
    today = date(2026, 12, 17)
    hours = [_hour(8, 29.0), _hour(14, 38.0), _hour(20, 31.0)]
    data = _make_hourly_day(today, hours, condition="Sunny")
    p = build_daily_weather_profile(data, target_date=today)
    assert p.temp_variation == 9.0
    assert p.min_feels_like == 29.0
    assert p.needs_removable_layer is False
    assert p.avoid_heavy_layers is True
    assert p.model_weather_label == "Hot"


# 6. 32C, 85% humidity, 10% rain -> Hot, NO umbrella (humidity != rain)
def test_06_hot_high_humidity_low_rain_no_umbrella():
    today = date(2026, 12, 17)
    hours = [_hour(h, 32.0, feels=36.0, rain_prob=10, humidity=85, code=2) for h in range(8, 20)]
    data = _make_hourly_day(today, hours, condition="Humid & Cloudy")
    p = build_daily_weather_profile(data, target_date=today)
    assert p.thermal_band == "very_hot"
    assert p.humidity == 85
    assert p.umbrella_action == "none"
    assert p.model_weather_label == "Hot"


# 7. 10C cold & sunny with high UV (7.0) -> Cold + sunglasses recommended
def test_07_cold_sunny_high_uv_sunglasses_and_warm_layers():
    today = date(2026, 12, 17)
    hours = [_hour(h, 10.0, feels=9.0, rain_prob=0, uv=7.0, code=0) for h in range(9, 18)]
    data = _make_hourly_day(today, hours, condition="Sunny")
    p = build_daily_weather_profile(data, target_date=today, has_outdoor_activity=True)
    assert p.thermal_band == "cold"
    assert p.needs_warm_outerwear is True
    assert p.sunglasses_action == "recommended"
    assert p.umbrella_action == "none"
    assert p.model_weather_label == "Cold"


# 8. 29C warm & rainy -> avoid_heavy_layers True AND umbrella recommended
def test_08_warm_and_rainy_no_winter_layers():
    today = date(2026, 12, 17)
    hours = [_hour(h, 29.0, feels=30.0, rain_prob=80, precip=2.0, code=61) for h in range(9, 20)]
    data = _make_hourly_day(today, hours, condition="Rain")
    p = build_daily_weather_profile(data, target_date=today)
    assert p.thermal_band == "warm"
    assert p.avoid_heavy_layers is True
    assert p.needs_warm_outerwear is False
    assert p.umbrella_action == "recommended"
    assert p.model_weather_label == "Rainy"


# 9. 10C cold & rainy -> needs_warm_outerwear True AND umbrella recommended
def test_09_cold_and_rainy_layers_plus_umbrella():
    today = date(2026, 12, 17)
    hours = [_hour(h, 10.0, feels=8.0, rain_prob=85, precip=3.0, wind=18.0, code=63) for h in range(9, 20)]
    data = _make_hourly_day(today, hours, condition="Rain")
    p = build_daily_weather_profile(data, target_date=today)
    assert p.thermal_band == "cold"
    assert p.needs_warm_outerwear is True
    assert p.umbrella_action == "recommended"
    assert p.rainwear_action == "recommended"
    assert p.model_weather_label == "Rainy"


# 10. 26C strong wind (35 km/h), 5% rain -> No umbrella, no warm jacket
def test_10_mild_strong_wind_low_rain_no_umbrella_no_jacket():
    today = date(2026, 12, 17)
    hours = [_hour(h, 26.0, feels=25.0, rain_prob=5, wind=35.0, gusts=48.0, code=2) for h in range(9, 20)]
    data = _make_hourly_day(today, hours, condition="Windy")
    p = build_daily_weather_profile(data, target_date=today)
    assert p.umbrella_action == "none"
    assert p.rainwear_action == "none"
    assert p.needs_warm_outerwear is False
    assert p.needs_removable_layer is False


# 11. Cloudy wedding evening (18-22) with 10% rain -> No umbrella, no sunglasses at night
def test_11_cloudy_evening_wedding_low_rain_no_umbrella_no_sunglasses():
    today = date(2026, 12, 17)
    hours = [_hour(h, 23.0, rain_prob=10, uv=0.0, code=3) for h in range(18, 23)]
    data = _make_hourly_day(today, hours, condition="Cloudy")
    p = build_daily_weather_profile(data, target_date=today, activity_window=(18, 22))
    assert p.umbrella_action == "none"
    assert p.sunglasses_action == "none"


# 12. Luxury event with high wind + heavy rain -> prefers rainwear_action over umbrella
def test_12_high_wind_heavy_rain_prefers_rainwear():
    today = date(2026, 12, 17)
    hours = [_hour(h, 22.0, rain_prob=85, precip=4.0, wind=38.0, code=65) for h in range(10, 20)]
    data = _make_hourly_day(today, hours, condition="Storm")
    p = build_daily_weather_profile(data, target_date=today)
    assert p.rainwear_action == "recommended"
    assert p.umbrella_action == "optional"


# 13. Daily-only forecast fallback (no hourly_by_date)
def test_13_daily_only_forecast_fallback():
    today = date(2026, 12, 17)
    data = {
        "available": True,
        "condition": "Partly Cloudy",
        "daily_forecast": {
            today.isoformat(): {
                "high_temp": 26.0,
                "low_temp": 18.0,
                "rain_probability": 20,
                "humidity": 55,
                "wind_speed": 12.0,
                "uv_index": 5.0,
                "condition": "Partly Cloudy",
            }
        },
    }
    p = build_daily_weather_profile(data, target_date=today)
    assert p.available is True
    assert p.forecast_resolution == "daily"
    assert p.representative_temp == 22.0
    assert p.temp_variation == 8.0
    assert p.needs_removable_layer is True
    assert p.umbrella_action == "none"


# 14. Weather unavailable -> available=False, never fabricates 0C or 0%
def test_14_weather_unavailable_no_fabricated_zeros():
    today = date(2026, 12, 17)
    p = build_daily_weather_profile({"available": False}, target_date=today)
    assert p.available is False
    assert p.forecast_resolution == "unavailable"
    assert p.representative_temp is None
    assert p.max_rain_probability is None
    assert p.umbrella_action == "none"


# 15. ExtraTrees model weather adapter uses profile's 4 supported classes cleanly
def test_15_extratrees_weather_adapter_compatibility():
    svc = ExtraTreesRankerService()
    for label in ("Hot", "Mild", "Cold", "Rainy"):
        mapped = svc._map_weather_label({"weather_profile": {"model_weather_label": label}}, True)
        assert mapped == label
    assert svc._map_weather_label(None, False) == "Mild"
    assert normalize_rain_probability(0.75) == 75
    assert classify_thermal_band(33.0) == "very_hot"
    assert classify_thermal_band(5.0) == "very_cold"
