import math
from app.core.config import get_settings


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def estimate_delivery_eta(
    prep_minutes_list: list[int],
    restaurant_lat: float | None,
    restaurant_lng: float | None,
    user_lat: float | None = None,
    user_lng: float | None = None,
) -> dict:
    """
    Estimate delivery ETA using max(prep_minutes) + travel_minutes + buffer.
    When user coordinates are absent, uses a conservative default travel estimate
    and marks eta_is_estimated=True.
    """
    settings = get_settings()
    prep_minutes = max(prep_minutes_list) if prep_minutes_list else 15
    buffer_minutes = settings.DELIVERY_BUFFER_MINUTES

    if (
        restaurant_lat is not None
        and restaurant_lng is not None
        and user_lat is not None
        and user_lng is not None
    ):
        dist = round(haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng), 2)
        travel_minutes = max(5, math.ceil((dist / settings.DELIVERY_AVERAGE_SPEED_KMPH) * 60))
        eta_is_estimated = False
    else:
        dist = None
        travel_minutes = 15
        eta_is_estimated = True

    return {
        "preparation_minutes": prep_minutes,
        "travel_minutes": travel_minutes + buffer_minutes,
        "distance_km": dist,
        "estimated_delivery_minutes": prep_minutes + travel_minutes + buffer_minutes,
        "eta_is_estimated": eta_is_estimated,
    }
