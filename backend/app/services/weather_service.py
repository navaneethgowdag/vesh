import asyncio
import json
import time
import logging
from datetime import date, timedelta
from typing import Dict, Any, Optional, Tuple
import httpx
from fastapi import HTTPException, status
from app.core.config import get_settings
from app.core.redis import get_async_redis_client

logger = logging.getLogger(__name__)
settings = get_settings()

WMO_WEATHER_CODES = {
    0: ("Sunny", "sun", "Clear blue skies. Perfect weather for showcasing your style."),
    1: ("Partly Cloudy", "cloud-sun", "Mainly clear with mild sun. Lightweight layers ideal."),
    2: ("Partly Cloudy", "cloud-sun", "Scattered clouds with pleasant ambient light."),
    3: ("Cloudy", "cloud", "Overcast skies. Soft diffused light; chic monochrome tones look great."),
    45: ("Foggy", "cloud", "Misty and foggy atmosphere. Cozy knitwear recommended."),
    48: ("Foggy", "cloud", "Depositing rime fog. Layer up with a warm structured coat."),
    51: ("Light Rain", "cloud-rain", "Light drizzle in the air. Water-resistant outerwear recommended."),
    53: ("Light Rain", "cloud-rain", "Moderate drizzle. A classic trench coat will keep you stylish."),
    55: ("Light Rain", "cloud-rain", "Dense drizzle. Bring an umbrella and sturdy leather shoes."),
    56: ("Light Rain", "cloud-rain", "Freezing drizzle. Thermal layers and weatherproof boots advised."),
    57: ("Light Rain", "cloud-rain", "Heavy freezing drizzle. Insulated water-repellent jacket recommended."),
    61: ("Light Rain", "cloud-rain", "Slight rain. Stylish rain jacket or trench coat is ideal."),
    63: ("Light Rain", "cloud-rain", "Steady rain showers. Layer a waterproof shell and boots."),
    65: ("Light Rain", "cloud-rain", "Heavy rainfall. Full rainwear and protective footwear essential."),
    66: ("Light Rain", "cloud-rain", "Freezing rain. Keep warm and dry with waterproof outer layers."),
    67: ("Light Rain", "cloud-rain", "Heavy freezing rain. Heavy winter coat and non-slip boots required."),
    71: ("Snow", "cloud-snow", "Slight snowfall. Warm wool coats, scarves, and boots are perfect."),
    73: ("Snow", "cloud-snow", "Moderate snowfall. Insulated outerwear and winter essentials."),
    75: ("Snow", "cloud-snow", "Heavy snowfall. Substantial winter parka and thermal layers required."),
    77: ("Snow", "cloud-snow", "Snow grains falling. Crisp winter aesthetic with cozy knitwear."),
    80: ("Light Rain", "cloud-rain", "Passing rain showers. Quick-drying fabrics and light jackets."),
    81: ("Light Rain", "cloud-rain", "Moderate showers. Pair waterproof outerwear with durable pants."),
    82: ("Light Rain", "cloud-rain", "Violent rain showers. Stay covered with heavy rainproof gear."),
    85: ("Snow", "cloud-snow", "Slight snow showers. Wool blend overcoats and stylish beanies."),
    86: ("Snow", "cloud-snow", "Heavy snow showers. Thick winter down jacket and insulated boots."),
    95: ("Thunderstorm", "cloud-lightning", "Thunderstorm active. Sturdy weather-resistant attire."),
    96: ("Thunderstorm", "cloud-lightning", "Thunderstorm with hail. Protective and durable layers recommended."),
    99: ("Thunderstorm", "cloud-lightning", "Severe thunderstorm with heavy hail. Stay indoors or dress warmly."),
}

# In-memory fallbacks when Redis is disabled or offline
_mem_geo_cache: Dict[str, Tuple[float, float, str, str]] = {}
_mem_rev_geo_cache: Dict[str, Tuple[str, str]] = {}
_mem_weather_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
_mem_stale_weather_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}

WEATHER_CACHE_TTL = 900       # 15 minutes
STALE_WEATHER_FALLBACK_TTL = 7200  # 2 hours fallback only if live Open-Meteo fails
GEO_CACHE_TTL = 86400         # 24 hours


class WeatherService:
    def __init__(self):
        self.geocoding_url = "https://geocoding-api.open-meteo.com/v1/search"
        self.forecast_url = "https://api.open-meteo.com/v1/forecast"

    async def geocode_city(self, city: str) -> Optional[Tuple[float, float, str, str]]:
        """
        Geocode city name to (lat, lon, resolved_city, country) via Open-Meteo Geocoding API.
        Caches results in Redis (or in-memory) for 24 hours.
        """
        clean_name = city.strip()
        if not clean_name:
            return None

        cache_key = f"weather:geo:{clean_name.lower()}"

        # 1. Check Redis cache
        redis_client = get_async_redis_client()
        if redis_client is not None:
            try:
                cached = await redis_client.get(cache_key)
                if cached:
                    data = json.loads(cached)
                    return (data[0], data[1], data[2], data[3])
            except Exception as re:
                logger.debug(f"[WeatherService] Redis geocode get notice: {re}")

        # 2. Check in-memory cache
        if clean_name.lower() in _mem_geo_cache:
            return _mem_geo_cache[clean_name.lower()]

        queries_to_try = [clean_name]
        if "," in clean_name:
            base_city = clean_name.split(",")[0].strip()
            if base_city and base_city.lower() != clean_name.lower():
                queries_to_try.append(base_city)

        headers = {"User-Agent": "TailorBirdApp/1.0 (+https://tailorbird.tech)"}
        for query_str in queries_to_try:
            for attempt in range(2):
                try:
                    async with httpx.AsyncClient(timeout=6.0, headers=headers) as client:
                        resp = await client.get(
                            self.geocoding_url,
                            params={"name": query_str, "count": 1, "language": "en", "format": "json"},
                        )
                        if resp.status_code == 200:
                            data = resp.json()
                            results = data.get("results")
                            if results and len(results) > 0:
                                first = results[0]
                                res = (
                                    float(first["latitude"]),
                                    float(first["longitude"]),
                                    first.get("name", query_str),
                                    first.get("country_code", first.get("country", "")).upper(),
                                )
                                _mem_geo_cache[clean_name.lower()] = res
                                if redis_client is not None:
                                    try:
                                        await redis_client.setex(cache_key, GEO_CACHE_TTL, json.dumps(list(res)))
                                    except Exception:
                                        pass
                                return res
                            break  # Empty result for this query variant; try next variant
                except Exception as e:
                    logger.warning(f"Open-Meteo geocoding error for '{query_str}' (attempt {attempt + 1}): {e}")
                    if attempt == 0:
                        await asyncio.sleep(0.1)

        return None

    async def search_cities(self, query: str, limit: int = 6) -> list[Dict[str, Any]]:
        """
        Search matching cities in real time via Open-Meteo Geocoding API.
        Returns normalized city suggestions for frontend autocomplete.
        """
        clean_name = (query or "").strip()
        if len(clean_name) < 2:
            return []

        cache_key = f"weather:search:{clean_name.lower()}:{limit}"
        redis_client = get_async_redis_client()
        if redis_client is not None:
            try:
                cached = await redis_client.get(cache_key)
                if cached:
                    return json.loads(cached)
            except Exception:
                pass

        headers = {"User-Agent": "TailorBirdApp/1.0 (+https://tailorbird.tech)"}
        try:
            async with httpx.AsyncClient(timeout=6.0, headers=headers) as client:
                resp = await client.get(
                    self.geocoding_url,
                    params={"name": clean_name, "count": limit, "language": "en", "format": "json"},
                )
                if resp.status_code != 200:
                    return []
                data = resp.json()
                results = data.get("results") or []
                suggestions: list[Dict[str, Any]] = []
                seen: set[str] = set()
                for item in results:
                    name = (item.get("name") or "").strip()
                    admin1 = (item.get("admin1") or "").strip()
                    country_code = (item.get("country_code") or item.get("country") or "").strip().upper()
                    if not name:
                        continue
                    label_parts = [name]
                    if admin1 and admin1.lower() != name.lower():
                        label_parts.append(admin1)
                    if country_code:
                        label_parts.append(country_code)
                    label = ", ".join(label_parts)
                    dedup_key = label.lower()
                    if dedup_key in seen:
                        continue
                    seen.add(dedup_key)
                    suggestions.append({
                        "name": name,
                        "admin1": admin1,
                        "country": country_code,
                        "label": label,
                        "latitude": float(item["latitude"]),
                        "longitude": float(item["longitude"]),
                    })
                if redis_client is not None and suggestions:
                    try:
                        await redis_client.setex(cache_key, GEO_CACHE_TTL, json.dumps(suggestions))
                    except Exception:
                        pass
                return suggestions
        except Exception as e:
            logger.warning(f"City search error for '{clean_name}': {e}")
            return []

    async def reverse_geocode(self, lat: float, lon: float) -> Tuple[str, str]:
        """
        Resolve real city and country from GPS latitude and longitude.
        Caches in Redis (or in-memory) for 24 hours.
        """
        cache_key = f"weather:rev:{lat:.2f}:{lon:.2f}"

        # 1. Check Redis cache
        redis_client = get_async_redis_client()
        if redis_client is not None:
            try:
                cached = await redis_client.get(cache_key)
                if cached:
                    data = json.loads(cached)
                    return (data[0], data[1])
            except Exception as re:
                logger.debug(f"[WeatherService] Redis reverse geocode get notice: {re}")

        # 2. Check in-memory cache
        mem_key = f"{lat:.2f}:{lon:.2f}"
        if mem_key in _mem_rev_geo_cache:
            return _mem_rev_geo_cache[mem_key]

        res = (f"{lat:.2f}, {lon:.2f}", "")

        # 1. Try BigDataCloud free client reverse geocoding
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(
                    "https://api.bigdatacloud.net/data/reverse-geocode-client",
                    params={"latitude": lat, "longitude": lon, "localityLanguage": "en"},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    city = (
                        data.get("city")
                        or data.get("locality")
                        or data.get("principalSubdivision")
                        or f"{lat:.2f}, {lon:.2f}"
                    )
                    country = data.get("countryCode") or data.get("countryName") or ""
                    res = (city, country.upper())
        except Exception as e:
            logger.warning(f"BigDataCloud reverse geocode error for ({lat}, {lon}): {e}")

        # 2. Try OpenStreetMap Nominatim if BigDataCloud did not resolve city name
        if res[0] == f"{lat:.2f}, {lon:.2f}":
            try:
                async with httpx.AsyncClient(timeout=5.0, headers={"User-Agent": "StyleSphereApp/1.0"}) as client:
                    resp = await client.get(
                        "https://nominatim.openstreetmap.org/reverse",
                        params={"lat": lat, "lon": lon, "format": "json"},
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        address = data.get("address", {})
                        city = (
                            address.get("city")
                            or address.get("town")
                            or address.get("village")
                            or address.get("suburb")
                            or address.get("county")
                            or f"{lat:.2f}, {lon:.2f}"
                        )
                        country = address.get("country_code", "").upper()
                        res = (city, country)
            except Exception as e:
                logger.warning(f"Nominatim reverse geocode error for ({lat}, {lon}): {e}")

        # Save to memory and Redis
        _mem_rev_geo_cache[mem_key] = res
        if redis_client is not None:
            try:
                await redis_client.setex(cache_key, GEO_CACHE_TTL, json.dumps(list(res)))
            except Exception:
                pass

        return res

    async def get_weekly_forecast(
        self,
        city: Optional[str] = None,
        start_date: Optional[date] = None,
        days: int = 7,
    ) -> Dict[date, Dict[str, Any]]:
        """
        Fetch weather context for an entire week with a single upstream/cached weather lookup.
        Uses Open-Meteo's daily forecast array when dates fall in the forecast window, and
        gracefully falls back to baseline/city conditions outside the forecast horizon.
        """
        start = start_date or date.today()
        base = await self.get_current_weather(city=city)
        daily_map: Dict[str, Dict[str, Any]] = base.get("daily_forecast") or {}

        weekly: Dict[date, Dict[str, Any]] = {}
        for offset in range(max(1, days)):
            cur_dt = start + timedelta(days=offset)
            iso_key = cur_dt.isoformat()
            day_fc = daily_map.get(iso_key)
            if isinstance(day_fc, dict):
                weekly[cur_dt] = {
                    **base,
                    **day_fc,
                    "available": True,
                    "forecast_date": iso_key,
                    "forecast_source": "open_meteo_daily",
                }
            else:
                weekly[cur_dt] = {
                    **base,
                    "available": bool(base.get("temp") is not None or base.get("available", True)),
                    "forecast_date": iso_key,
                    "forecast_source": "baseline_fallback",
                }
        return weekly

    async def get_current_weather(
        self,
        city: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Fetch real live weather from Open-Meteo API.
        Caches responses per coordinate grid for 15 minutes (900s) to avoid repeated outbound calls.
        """
        lat = latitude
        lon = longitude
        resolved_city = city.strip() if city else ""
        resolved_country = ""

        # Case A: Live GPS coordinates supplied
        if lat is not None and lon is not None:
            if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid coordinates: latitude must be in [-90, 90], longitude in [-180, 180]. Got ({lat}, {lon}).",
                )
            if not resolved_city or resolved_city.lower() in ("current location", "live location"):
                resolved_city, resolved_country = await self.reverse_geocode(lat, lon)

        # Case B: City name supplied
        elif resolved_city:
            geocoded = await self.geocode_city(resolved_city)
            if geocoded:
                lat, lon, resolved_city, resolved_country = geocoded
            else:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"City '{resolved_city}' could not be located on the global weather grid.",
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Location coordinates or city name must be provided.",
            )

        # Cache lookup using rounded coordinates (0.01 deg ~= 1.1 km precision)
        cache_key = f"weather:forecast:{lat:.2f}:{lon:.2f}"

        # 1. Check Redis cache
        redis_client = get_async_redis_client()
        if redis_client is not None:
            try:
                cached = await redis_client.get(cache_key)
                if cached:
                    cached_data = json.loads(cached)
                    # Preserve resolved city/country from current request
                    if resolved_city and not cached_data.get("city"):
                        cached_data["city"] = resolved_city
                    return cached_data
            except Exception as re:
                logger.debug(f"[WeatherService] Redis weather get notice: {re}")

        # 2. Check in-memory cache
        mem_key = f"{lat:.2f}:{lon:.2f}"
        if mem_key in _mem_weather_cache:
            ts, cached_data = _mem_weather_cache[mem_key]
            if time.time() - ts < WEATHER_CACHE_TTL:
                return dict(cached_data)

        # Query Open-Meteo Forecast API with real coordinates (with fast transient retry)
        last_exc: Optional[Exception] = None
        for attempt in range(2):
            try:
                async with httpx.AsyncClient(timeout=6.0, headers={"User-Agent": "TailorBirdApp/1.0"}) as client:
                    params = {
                        "latitude": lat,
                        "longitude": lon,
                        "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,rain,weather_code,wind_speed_10m",
                        "hourly": "temperature_2m,apparent_temperature,precipitation_probability,precipitation,relative_humidity_2m,wind_speed_10m,wind_gusts_10m,uv_index,weather_code",
                        "daily": "weather_code,temperature_2m_max,temperature_2m_min,uv_index_max,precipitation_probability_max",
                        "forecast_days": 14,
                        "timezone": "auto",
                    }
                    resp = await client.get(self.forecast_url, params=params)
                    if resp.status_code != 200:
                        last_exc = HTTPException(
                            status_code=status.HTTP_502_BAD_GATEWAY,
                            detail="Open-Meteo weather service is temporarily unavailable.",
                        )
                        if attempt == 0:
                            await asyncio.sleep(0.1)
                            continue
                        break

                    data = resp.json()
                    current = data.get("current", {})
                    hourly = data.get("hourly", {})
                    daily = data.get("daily", {})

                    temp = round(float(current.get("temperature_2m", 0.0)), 1)
                    feels_like = round(float(current.get("apparent_temperature", temp)), 1)
                    humidity = int(current.get("relative_humidity_2m", 0))
                    w_code = int(current.get("weather_code", 0))
                    wind_speed = round(float(current.get("wind_speed_10m", 0.0)), 1)
                    precipitation = round(float(current.get("precipitation", 0.0)), 2)

                    rain_prob = 0
                    if daily.get("precipitation_probability_max") and daily["precipitation_probability_max"]:
                        rain_prob = int(daily["precipitation_probability_max"][0] or 0)
                    elif precipitation > 0:
                        rain_prob = min(100, int(precipitation * 30))

                    high_temp = temp
                    if daily.get("temperature_2m_max") and daily["temperature_2m_max"] and daily["temperature_2m_max"][0] is not None:
                        high_temp = round(float(daily["temperature_2m_max"][0]), 1)

                    low_temp = temp
                    if daily.get("temperature_2m_min") and daily["temperature_2m_min"] and daily["temperature_2m_min"][0] is not None:
                        low_temp = round(float(daily["temperature_2m_min"][0]), 1)

                    uv_index = 0.0
                    if daily.get("uv_index_max") and daily["uv_index_max"] and daily["uv_index_max"][0] is not None:
                        uv_index = round(float(daily["uv_index_max"][0]), 1)

                    cond_name, icon_name, default_summary = WMO_WEATHER_CODES.get(
                        w_code,
                        ("Partly Cloudy", "cloud-sun", f"Conditions in {resolved_city}."),
                    )

                    is_rainy = w_code >= 51 or rain_prob >= 50 or precipitation > 0.2
                    is_cloudy = w_code in (3, 45, 48) and not is_rainy
                    is_sunny = (w_code == 0 or (w_code in (1, 2) and rain_prob < 35 and uv_index >= 5.0)) and not is_rainy and not is_cloudy

                    hourly_by_date: Dict[str, List[Dict[str, Any]]] = {}
                    h_times = hourly.get("time") or []
                    h_temp = hourly.get("temperature_2m") or []
                    h_app = hourly.get("apparent_temperature") or []
                    h_rp = hourly.get("precipitation_probability") or []
                    h_prec = hourly.get("precipitation") or []
                    h_hum = hourly.get("relative_humidity_2m") or []
                    h_wind = hourly.get("wind_speed_10m") or []
                    h_gust = hourly.get("wind_gusts_10m") or []
                    h_uv = hourly.get("uv_index") or []
                    h_code = hourly.get("weather_code") or []
                    for h_idx, h_iso in enumerate(h_times):
                        if not h_iso or "T" not in str(h_iso):
                            continue
                        d_part, t_part = str(h_iso).split("T", 1)
                        try:
                            hr_num = int(t_part.split(":")[0])
                        except (ValueError, IndexError):
                            continue
                        hourly_by_date.setdefault(d_part, []).append({
                            "hour": hr_num,
                            "temperature_2m": h_temp[h_idx] if h_idx < len(h_temp) else None,
                            "apparent_temperature": h_app[h_idx] if h_idx < len(h_app) else None,
                            "precipitation_probability": h_rp[h_idx] if h_idx < len(h_rp) else None,
                            "precipitation": h_prec[h_idx] if h_idx < len(h_prec) else None,
                            "relative_humidity_2m": h_hum[h_idx] if h_idx < len(h_hum) else None,
                            "wind_speed_10m": h_wind[h_idx] if h_idx < len(h_wind) else None,
                            "wind_gusts_10m": h_gust[h_idx] if h_idx < len(h_gust) else None,
                            "uv_index": h_uv[h_idx] if h_idx < len(h_uv) else None,
                            "weather_code": h_code[h_idx] if h_idx < len(h_code) else None,
                        })

                    daily_forecast: Dict[str, Dict[str, Any]] = {}
                    d_times = daily.get("time") or []
                    d_codes = daily.get("weather_code") or []
                    d_tmax = daily.get("temperature_2m_max") or []
                    d_tmin = daily.get("temperature_2m_min") or []
                    d_rain = daily.get("precipitation_probability_max") or []
                    d_uv = daily.get("uv_index_max") or []
                    for idx, iso_day in enumerate(d_times):
                        if not iso_day:
                            continue
                        dc = int(d_codes[idx]) if idx < len(d_codes) and d_codes[idx] is not None else w_code
                        d_hi = round(float(d_tmax[idx]), 1) if idx < len(d_tmax) and d_tmax[idx] is not None else high_temp
                        d_lo = round(float(d_tmin[idx]), 1) if idx < len(d_tmin) and d_tmin[idx] is not None else low_temp
                        d_mid = round((d_hi + d_lo) / 2.0, 1)
                        d_rp = int(d_rain[idx] or 0) if idx < len(d_rain) and d_rain[idx] is not None else rain_prob
                        d_uvv = round(float(d_uv[idx]), 1) if idx < len(d_uv) and d_uv[idx] is not None else uv_index
                        d_cond, d_icon, d_sum = WMO_WEATHER_CODES.get(
                            dc,
                            ("Partly Cloudy", "cloud-sun", f"Conditions in {resolved_city}."),
                        )
                        d_rainy = dc >= 51 or d_rp >= 45
                        d_cloudy = dc in (3, 45, 48)
                        d_sunny = (dc == 0 or (dc in (1, 2) and d_rp < 35 and d_uvv >= 5.0)) and not d_rainy and not d_cloudy
                        daily_forecast[str(iso_day)] = {
                            "temp": d_mid,
                            "feels_like": d_mid,
                            "high_temp": d_hi,
                            "low_temp": d_lo,
                            "humidity": humidity,
                            "weather_condition": d_cond,
                            "condition": d_cond,
                            "weather_code": dc,
                            "icon": d_icon,
                            "rain_probability": d_rp,
                            "uv_index": d_uvv,
                            "is_rainy": d_rainy,
                            "is_cloudy": d_cloudy,
                            "is_sunny": d_sunny,
                            "summary": f"{d_cond} in {resolved_city}. {d_sum}",
                        }

                    result = {
                        "city": resolved_city,
                        "country": resolved_country,
                        "temp": temp,
                        "feels_like": feels_like,
                        "humidity": humidity,
                        "weather_condition": cond_name,
                        "condition": cond_name,
                        "weather_code": w_code,
                        "icon": icon_name,
                        "rain_probability": rain_prob,
                        "precipitation": precipitation,
                        "wind_speed": wind_speed,
                        "uv_index": uv_index,
                        "high_temp": high_temp,
                        "low_temp": low_temp,
                        "latitude": lat,
                        "longitude": lon,
                        "is_rainy": is_rainy,
                        "is_cloudy": is_cloudy,
                        "is_sunny": is_sunny,
                        "hourly_by_date": hourly_by_date,
                        "daily_forecast": daily_forecast,
                        "summary": f"{cond_name} in {resolved_city}. {default_summary}",
                    }
                    from app.services.weather_profile_service import build_daily_weather_profile
                    result["weather_profile"] = build_daily_weather_profile(result).to_dict()

                    _mem_weather_cache[mem_key] = (time.time(), result)
                    _mem_stale_weather_cache[mem_key] = (time.time(), result)

                    if redis_client is not None:
                        try:
                            await redis_client.setex(cache_key, WEATHER_CACHE_TTL, json.dumps(result))
                        except Exception as set_err:
                            logger.debug(f"[WeatherService] Redis weather set notice: {set_err}")

                    return result

            except HTTPException as he:
                last_exc = he
                break
            except Exception as e:
                last_exc = e
                logger.warning(f"Open-Meteo weather query error (attempt {attempt + 1}) for ({lat}, {lon}): {e}")
                if attempt == 0:
                    await asyncio.sleep(0.1)

        # Transient failure recovery: serve recent cached real observation (<= 2h) if available
        if mem_key in _mem_stale_weather_cache:
            stale_ts, stale_data = _mem_stale_weather_cache[mem_key]
            if time.time() - stale_ts < STALE_WEATHER_FALLBACK_TTL:
                fallback_copy = dict(stale_data)
                fallback_copy["stale"] = True
                return fallback_copy

        if isinstance(last_exc, HTTPException):
            raise last_exc
        logger.error(f"Failed to query Open-Meteo weather API for ({lat}, {lon}): {last_exc}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Live weather data is temporarily unreachable: {str(last_exc)}",
        )

    def get_cached_weather_sync(self, city: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """
        Return fresh/recent in-memory cached real weather synchronously without blocking on HTTP.
        Only matches the explicitly requested city (prevents cross-user location leakage).
        """
        if not city or not city.strip():
            return None
        clean_city = city.strip().lower()
        base_city = clean_city.split(",")[0].strip()

        coords = _mem_geo_cache.get(clean_city) or _mem_geo_cache.get(base_city)
        now = time.time()
        if coords:
            lat, lon, _, _ = coords
            mem_key = f"{lat:.2f}:{lon:.2f}"
            for cache_map, ttl in ((_mem_weather_cache, WEATHER_CACHE_TTL), (_mem_stale_weather_cache, STALE_WEATHER_FALLBACK_TTL)):
                entry = cache_map.get(mem_key)
                if entry and (now - entry[0]) < ttl:
                    return dict(entry[1])

        # Fallback scan matching resolved city name in memory caches
        for cache_map, ttl in ((_mem_weather_cache, WEATHER_CACHE_TTL), (_mem_stale_weather_cache, STALE_WEATHER_FALLBACK_TTL)):
            for ts, payload in cache_map.values():
                if (now - ts) < ttl:
                    p_city = (payload.get("city") or "").strip().lower()
                    if p_city and (p_city == clean_city or p_city == base_city):
                        return dict(payload)
        return None


weather_service = WeatherService()
