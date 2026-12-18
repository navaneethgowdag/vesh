"""
Centralized Daily Weather Profile & Outfit-Weather Interpretation Service.

Separates independent meteorological dimensions (temperature, feels-like, thermal
variation, precipitation probability/intensity, cloud cover, humidity, wind, UV)
across the user's relevant outfit-wearing window (default 06:00-22:00 local time,
or event/routine-specific hours).

Never treats cloud cover or overnight rain as daytime rain risk, never converts
missing data into 0C/0%, and maps cleanly to the ExtraTrees model's 4 supported
weather contexts ('Hot', 'Mild', 'Cold', 'Rainy').
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Tuple


# Configurable default temperature bands (deg C, feels-like primary)
TEMP_BAND_VERY_HOT = 32.0   # > 32
TEMP_BAND_WARM = 27.0       # 27 .. 32
TEMP_BAND_MILD = 20.0       # 20 .. <27
TEMP_BAND_COOL = 15.0       # 15 .. <20
TEMP_BAND_COLD = 8.0        # 8  .. <15 (<8 = very_cold)

# Configurable variation thresholds (deg C)
VARIATION_MODERATE = 5.0
VARIATION_LARGE = 9.0

# Configurable precipitation probability thresholds (%)
RAIN_PROB_LOW = 30
RAIN_PROB_MODERATE = 50
RAIN_PROB_HIGH = 70


@dataclass
class DailyWeatherProfile:
    relevant_date: str
    activity_window: Tuple[int, int] = (6, 22)
    available: bool = False
    forecast_resolution: str = "unavailable"  # hourly | daily | current_only | unavailable

    # Thermal metrics
    representative_temp: Optional[float] = None
    min_feels_like: Optional[float] = None
    max_feels_like: Optional[float] = None
    temp_variation: Optional[float] = None
    thermal_band: str = "mild"  # very_hot | warm | mild | cool | cold | very_cold
    morning_temp: Optional[float] = None
    afternoon_temp: Optional[float] = None
    evening_temp: Optional[float] = None

    # Precipitation (strictly separated from cloud cover & humidity)
    max_rain_probability: Optional[int] = None
    max_precipitation_mm: Optional[float] = None
    active_precipitation: bool = False
    rainy_hours: List[int] = field(default_factory=list)

    # Other dimensions
    humidity: Optional[int] = None
    sustained_wind_kmh: Optional[float] = None
    wind_gusts_kmh: Optional[float] = None
    max_uv_index: Optional[float] = None
    condition: str = ""

    # Decisions
    needs_removable_layer: bool = False
    needs_warm_outerwear: bool = False
    avoid_heavy_layers: bool = False
    umbrella_action: str = "none"   # none | optional | recommended
    rainwear_action: str = "none"   # none | optional | recommended
    sunglasses_action: str = "none" # none | optional | recommended
    model_weather_label: str = "Mild"  # Hot | Mild | Cold | Rainy
    explanations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "relevant_date": self.relevant_date,
            "activity_window": list(self.activity_window),
            "available": self.available,
            "forecast_resolution": self.forecast_resolution,
            "representative_temp": self.representative_temp,
            "min_feels_like": self.min_feels_like,
            "max_feels_like": self.max_feels_like,
            "temp_variation": self.temp_variation,
            "thermal_band": self.thermal_band,
            "morning_temp": self.morning_temp,
            "afternoon_temp": self.afternoon_temp,
            "evening_temp": self.evening_temp,
            "max_rain_probability": self.max_rain_probability,
            "max_precipitation_mm": self.max_precipitation_mm,
            "active_precipitation": self.active_precipitation,
            "rainy_hours": self.rainy_hours,
            "humidity": self.humidity,
            "sustained_wind_kmh": self.sustained_wind_kmh,
            "wind_gusts_kmh": self.wind_gusts_kmh,
            "max_uv_index": self.max_uv_index,
            "condition": self.condition,
            "needs_removable_layer": self.needs_removable_layer,
            "needs_warm_outerwear": self.needs_warm_outerwear,
            "avoid_heavy_layers": self.avoid_heavy_layers,
            "umbrella_action": self.umbrella_action,
            "rainwear_action": self.rainwear_action,
            "sunglasses_action": self.sunglasses_action,
            "model_weather_label": self.model_weather_label,
            "explanations": self.explanations,
        }


def classify_thermal_band(feels_like_c: Optional[float]) -> str:
    if feels_like_c is None:
        return "mild"
    if feels_like_c > TEMP_BAND_VERY_HOT:
        return "very_hot"
    if feels_like_c >= TEMP_BAND_WARM:
        return "warm"
    if feels_like_c >= TEMP_BAND_MILD:
        return "mild"
    if feels_like_c >= TEMP_BAND_COOL:
        return "cool"
    if feels_like_c >= TEMP_BAND_COLD:
        return "cold"
    return "very_cold"


def normalize_rain_probability(raw: Any) -> Optional[int]:
    """Normalize probability (0-100% or 0.0-1.0 fraction). Returns None if missing."""
    if raw is None:
        return None
    try:
        val = float(raw)
    except (TypeError, ValueError):
        return None
    if 0.0 < val <= 1.0 and isinstance(raw, float):
        val = val * 100.0
    return max(0, min(100, int(round(val))))


def build_daily_weather_profile(
    weather_data: Optional[Dict[str, Any]],
    *,
    target_date: Optional[date] = None,
    activity_window: Tuple[int, int] = (6, 22),
    has_outdoor_activity: bool = False,
) -> DailyWeatherProfile:
    """
    Build an authoritative DailyWeatherProfile from Open-Meteo / WeatherService output.
    Prioritizes hourly forecast entries within `activity_window` for `target_date`,
    falling back to daily forecast or current reading when hourly data is absent.
    """
    dt = target_date or date.today()
    iso_date = dt.isoformat()
    start_h, end_h = activity_window
    if start_h > end_h:
        start_h, end_h = 6, 22

    if not weather_data or weather_data.get("available") is False:
        return DailyWeatherProfile(relevant_date=iso_date, activity_window=(start_h, end_h), available=False)

    # Extract hourly entries for target_date within activity_window
    hourly_map: Dict[str, List[Dict[str, Any]]] = weather_data.get("hourly_by_date") or {}
    day_hours = hourly_map.get(iso_date) or []
    relevant_hours = [h for h in day_hours if start_h <= int(h.get("hour", 12)) <= end_h]

    profile = DailyWeatherProfile(
        relevant_date=iso_date,
        activity_window=(start_h, end_h),
        available=True,
        condition=str(weather_data.get("condition") or ""),
    )

    if relevant_hours:
        profile.forecast_resolution = "hourly"
        feels_vals = [
            float(h["apparent_temperature"] if h.get("apparent_temperature") is not None else h["temperature_2m"])
            for h in relevant_hours
            if h.get("temperature_2m") is not None or h.get("apparent_temperature") is not None
        ]
        if feels_vals:
            profile.min_feels_like = round(min(feels_vals), 1)
            profile.max_feels_like = round(max(feels_vals), 1)
            profile.temp_variation = round(profile.max_feels_like - profile.min_feels_like, 1)
            # Predominant active daytime temperature (median/daytime weighted)
            sorted_f = sorted(feels_vals)
            profile.representative_temp = round(sorted_f[len(sorted_f) // 2], 1)

        morn = [float(h["apparent_temperature"] if h.get("apparent_temperature") is not None else h["temperature_2m"]) for h in relevant_hours if 6 <= int(h.get("hour", 12)) < 12 and (h.get("temperature_2m") is not None or h.get("apparent_temperature") is not None)]
        aftn = [float(h["apparent_temperature"] if h.get("apparent_temperature") is not None else h["temperature_2m"]) for h in relevant_hours if 12 <= int(h.get("hour", 12)) < 18 and (h.get("temperature_2m") is not None or h.get("apparent_temperature") is not None)]
        even = [float(h["apparent_temperature"] if h.get("apparent_temperature") is not None else h["temperature_2m"]) for h in relevant_hours if 18 <= int(h.get("hour", 12)) <= 23 and (h.get("temperature_2m") is not None or h.get("apparent_temperature") is not None)]
        profile.morning_temp = round(sum(morn) / len(morn), 1) if morn else None
        profile.afternoon_temp = round(sum(aftn) / len(aftn), 1) if aftn else None
        profile.evening_temp = round(sum(even) / len(even), 1) if even else None

        rain_probs = [normalize_rain_probability(h.get("precipitation_probability")) for h in relevant_hours]
        valid_rps = [rp for rp in rain_probs if rp is not None]
        profile.max_rain_probability = max(valid_rps) if valid_rps else None

        precips = [float(h["precipitation"]) for h in relevant_hours if h.get("precipitation") is not None]
        profile.max_precipitation_mm = round(max(precips), 2) if precips else None

        profile.rainy_hours = [
            int(h["hour"])
            for h in relevant_hours
            if (normalize_rain_probability(h.get("precipitation_probability")) or 0) >= RAIN_PROB_MODERATE
            or float(h.get("precipitation") or 0.0) >= 0.2
            or int(h.get("weather_code") or 0) >= 51
        ]
        profile.active_precipitation = any(
            float(h.get("precipitation") or 0.0) >= 0.2 or int(h.get("weather_code") or 0) >= 51
            for h in relevant_hours
        )

        hums = [int(h["relative_humidity_2m"]) for h in relevant_hours if h.get("relative_humidity_2m") is not None]
        profile.humidity = int(round(sum(hums) / len(hums))) if hums else None

        winds = [float(h["wind_speed_10m"]) for h in relevant_hours if h.get("wind_speed_10m") is not None]
        profile.sustained_wind_kmh = round(max(winds), 1) if winds else None

        gusts = [float(h["wind_gusts_10m"]) for h in relevant_hours if h.get("wind_gusts_10m") is not None]
        profile.wind_gusts_kmh = round(max(gusts), 1) if gusts else None

        # Only consider UV during daylight hours (07:00-18:00) within activity window
        daylight_uvs = [
            float(h["uv_index"])
            for h in relevant_hours
            if 7 <= int(h.get("hour", 12)) <= 18 and h.get("uv_index") is not None
        ]
        profile.max_uv_index = round(max(daylight_uvs), 1) if daylight_uvs else None
    else:
        # Daily forecast or current reading fallback (do not fabricate hourly)
        daily_map = weather_data.get("daily_forecast") or {}
        day_fc = daily_map.get(iso_date)
        src = day_fc if isinstance(day_fc, dict) else weather_data
        profile.forecast_resolution = "daily" if isinstance(day_fc, dict) else "current_only"

        raw_temp = src.get("feels_like") if src.get("feels_like") is not None else src.get("temp")
        hi = src.get("high_temp")
        lo = src.get("low_temp")
        if raw_temp is not None:
            profile.representative_temp = round(float(raw_temp), 1)
        elif hi is not None and lo is not None:
            profile.representative_temp = round((float(hi) + float(lo)) / 2.0, 1)

        if lo is not None and hi is not None:
            profile.min_feels_like = round(float(lo), 1)
            profile.max_feels_like = round(float(hi), 1)
            profile.temp_variation = round(profile.max_feels_like - profile.min_feels_like, 1)
        elif profile.representative_temp is not None:
            profile.min_feels_like = profile.representative_temp
            profile.max_feels_like = profile.representative_temp
            profile.temp_variation = 0.0

        profile.max_rain_probability = normalize_rain_probability(src.get("rain_probability"))
        if src.get("precipitation") is not None:
            profile.max_precipitation_mm = round(float(src["precipitation"]), 2)
        profile.active_precipitation = bool(
            (profile.max_precipitation_mm or 0.0) >= 0.2
            or "rain" in (src.get("condition") or "").lower()
            or "drizzle" in (src.get("condition") or "").lower()
        )
        if src.get("humidity") is not None:
            profile.humidity = int(src["humidity"])
        if src.get("wind_speed") is not None:
            profile.sustained_wind_kmh = round(float(src["wind_speed"]), 1)
        if src.get("uv_index") is not None and start_h < 18:
            profile.max_uv_index = round(float(src["uv_index"]), 1)

    # 1. Thermal band & layering decisions
    profile.thermal_band = classify_thermal_band(profile.representative_temp)
    var = profile.temp_variation or 0.0
    min_fl = profile.min_feels_like
    rep_fl = profile.representative_temp

    if profile.thermal_band in ("very_hot", "warm"):
        profile.avoid_heavy_layers = True

    # Removable layer ONLY when an actual cooler period exists (min_fl < 20C), never for 29C-38C
    if profile.thermal_band in ("cool", "cold", "very_cold"):
        profile.needs_warm_outerwear = True
        profile.needs_removable_layer = True
    elif var >= VARIATION_MODERATE and min_fl is not None and min_fl < TEMP_BAND_MILD:
        profile.needs_removable_layer = True

    # Wind adjustment for cool conditions (never add warm jacket during hot windy weather)
    wind = profile.sustained_wind_kmh or 0.0
    if wind >= 15.0 and rep_fl is not None and rep_fl < TEMP_BAND_MILD:
        profile.needs_removable_layer = True

    # 2. Precipitation & Umbrella / Rainwear rules (strictly independent of cloud cover & humidity)
    rp = profile.max_rain_probability
    precip_mm = profile.max_precipitation_mm or 0.0
    if profile.active_precipitation or (rp is not None and rp >= RAIN_PROB_HIGH):
        if wind > 30.0:
            profile.rainwear_action = "recommended"
            profile.umbrella_action = "optional"
        else:
            profile.umbrella_action = "recommended"
            if precip_mm >= 2.5 or (has_outdoor_activity and rp is not None and rp >= RAIN_PROB_HIGH):
                profile.rainwear_action = "recommended"
    elif rp is not None and rp >= RAIN_PROB_MODERATE:
        if has_outdoor_activity:
            profile.umbrella_action = "recommended" if wind <= 30.0 else "optional"
            if wind > 30.0:
                profile.rainwear_action = "recommended"
        else:
            profile.umbrella_action = "optional"
    elif rp is not None and rp >= RAIN_PROB_LOW:
        profile.umbrella_action = "optional"
    else:
        profile.umbrella_action = "none"
        profile.rainwear_action = "none"

    # 3. UV & Sunglasses (daylight activity only, never for evening events)
    uv = profile.max_uv_index
    if start_h < 18 and uv is not None:
        if uv >= 6.0 and has_outdoor_activity:
            profile.sunglasses_action = "recommended"
        elif uv >= 3.0 and has_outdoor_activity:
            profile.sunglasses_action = "optional"

    # 4. ExtraTrees model weather adapter (4 supported classes: Hot, Mild, Cold, Rainy)
    if profile.umbrella_action == "recommended" or profile.rainwear_action == "recommended":
        profile.model_weather_label = "Rainy"
    elif profile.thermal_band in ("very_hot", "warm"):
        profile.model_weather_label = "Hot"
    elif profile.thermal_band in ("cool", "cold", "very_cold"):
        profile.model_weather_label = "Cold"
    else:
        profile.model_weather_label = "Mild"

    # 5. Natural-language explanations
    if profile.thermal_band in ("very_hot", "warm"):
        profile.explanations.append("Suitable for today's warm conditions.")
    elif profile.thermal_band in ("cool", "cold", "very_cold"):
        profile.explanations.append("Layered pieces fit today's cooler temperatures.")

    if profile.needs_removable_layer and profile.thermal_band in ("warm", "mild"):
        profile.explanations.append("A removable layer is useful during cooler morning or evening hours.")

    if profile.umbrella_action == "recommended":
        if profile.rainy_hours and min(profile.rainy_hours) >= 17:
            profile.explanations.append("Rain is expected later in the day, so an umbrella is recommended.")
        else:
            profile.explanations.append("Rain is expected during your active hours, so rain protection is recommended.")
    elif "cloud" in profile.condition.lower() and (rp is None or rp < RAIN_PROB_LOW):
        profile.explanations.append("Cloudy conditions are expected, but rain probability is low, so no rain protection is necessary.")

    return profile
