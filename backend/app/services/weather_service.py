import re
import httpx
from langsmith import traceable

from app.services.cache_service import sync_cache_get, sync_cache_set

WEATHER_CACHE_TTL = 900  # 15 minutes


@traceable(run_type="tool")
def get_weather(location: str) -> dict:
    """Fetch current weather for a city using Open-Meteo (no API key required) with Redis cache."""
    clean_loc = re.sub(r"[^a-zA-Z0-9\s,-]", "", (location or "")).strip()[:60]
    if not clean_loc:
        return {"available": False, "reason": "No location provided."}

    cache_key = f"weather:v1:{clean_loc.lower().replace(' ', '_')}"
    cached = sync_cache_get(cache_key)
    if cached is not None:
        return cached

    try:
        geo = httpx.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": clean_loc, "count": 1, "language": "en", "format": "json"},
            timeout=4.0,
        ).json()
        results = geo.get("results") or []
        if not results:
            return {"available": False, "location": clean_loc, "reason": "Location not found."}
        lat, lon = results[0]["latitude"], results[0]["longitude"]
        w = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": lat, "longitude": lon, "current": "temperature_2m,relative_humidity_2m,weather_code"},
            timeout=4.0,
        ).json()
        cur = w.get("current") or {}
        payload = {
            "available": True,
            "location": results[0].get("name", clean_loc),
            "temperature_celsius": cur.get("temperature_2m"),
            "humidity": cur.get("relative_humidity_2m"),
            "weather_code": cur.get("weather_code"),
            "source": "open-meteo",
        }
        sync_cache_set(cache_key, payload, WEATHER_CACHE_TTL)
        return payload
    except Exception:
        return {"available": False, "location": clean_loc, "reason": "Weather service unavailable."}
