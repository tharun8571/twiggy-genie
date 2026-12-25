from datetime import datetime
from zoneinfo import ZoneInfo

from app.models.user import User

DEFAULT_TIMEZONE = "Asia/Kolkata"


def get_current_time(user: User | None = None, timezone_name: str | None = None) -> dict:
    """Return dynamic timezone-aware current date, time, and day."""
    tz_name = timezone_name or DEFAULT_TIMEZONE
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz_name = DEFAULT_TIMEZONE
        tz = ZoneInfo(tz_name)
    now = datetime.now(tz)
    return {
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M"),
        "timezone": tz_name,
        "day": now.strftime("%A"),
        "datetime": now.isoformat(),
    }


def get_user_location(user: User | None = None) -> dict:
    """Resolve user city-level location from authenticated profile."""
    city = (user.city.strip() if user and user.city else None)
    return {
        "city": city,
        "country": "India" if city else None,
        "timezone": DEFAULT_TIMEZONE,
        "source": "saved_profile" if city else "unavailable",
    }


def get_meal_period(local_time_hhmm: str) -> dict:
    """Determine meal period from user's local HH:MM time."""
    hour = int(local_time_hhmm.split(":")[0])
    if 6 <= hour <= 10:
        period = "breakfast"
    elif 11 <= hour <= 14:
        period = "lunch"
    elif 15 <= hour <= 17:
        period = "snacks"
    elif 18 <= hour <= 22:
        period = "dinner"
    else:
        period = "late_night"
    return {"meal_period": period, "local_time": local_time_hhmm}


def build_user_context(user: User | None = None) -> dict:
    """Build unified user context (location, current_time, meal_period)."""
    loc = get_user_location(user)
    ct = get_current_time(user, timezone_name=loc["timezone"])
    mp = get_meal_period(ct["time"])
    return {
        "current_time": ct,
        "location": loc,
        "meal_period": mp["meal_period"],
    }


def format_user_context_for_prompt(user: User | None = None) -> str:
    """Format unified user context for ADK/Voice system instructions."""
    ctx = build_user_context(user)
    ct = ctx["current_time"]
    loc = ctx["location"]
    return (
        "\n\nCurrent User Context:\n"
        f"- Date & Time: {ct['date']} {ct['time']} ({ct['day']}, {ct['timezone']})\n"
        f"- Meal Period: {ctx['meal_period']}\n"
        f"- City: {loc['city'] or 'not set (ask user if needed)'}"
    )
