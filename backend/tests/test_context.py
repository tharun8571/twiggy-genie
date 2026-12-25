import uuid

from app.guardrails.tool_gateway import evaluate_tool_call
from app.models.user import User
from app.services.context_service import (
    build_user_context,
    get_current_time,
    get_meal_period,
    get_user_location,
)
from app.services.weather_service import get_weather


def test_get_current_time_timezone() -> None:
    ct = get_current_time(timezone_name="Asia/Kolkata")
    assert ct["timezone"] == "Asia/Kolkata"
    assert len(ct["date"]) == 10
    assert len(ct["time"]) == 5

    fallback = get_current_time(timezone_name="Invalid/Zone")
    assert fallback["timezone"] == "Asia/Kolkata"


def test_get_user_location_from_profile() -> None:
    u = User(id=uuid.uuid4(), email="ctx@test.local", city="Bengaluru", allergens=[])
    loc = get_user_location(u)
    assert loc["city"] == "Bengaluru"
    assert loc["source"] == "saved_profile"

    empty_loc = get_user_location(None)
    assert empty_loc["city"] is None
    assert empty_loc["source"] == "unavailable"


def test_meal_period_boundaries() -> None:
    assert get_meal_period("08:30")["meal_period"] == "breakfast"
    assert get_meal_period("12:30")["meal_period"] == "lunch"
    assert get_meal_period("16:15")["meal_period"] == "snacks"
    assert get_meal_period("20:00")["meal_period"] == "dinner"
    assert get_meal_period("23:30")["meal_period"] == "late_night"
    assert get_meal_period("00:00")["meal_period"] == "late_night"


def test_build_user_context() -> None:
    u = User(id=uuid.uuid4(), email="ctx2@test.local", city="Mumbai", allergens=[])
    ctx = build_user_context(u)
    assert ctx["location"]["city"] == "Mumbai"
    assert ctx["meal_period"] in {"breakfast", "lunch", "snacks", "dinner", "late_night"}


def test_weather_guardrail_and_empty_location() -> None:
    decision = evaluate_tool_call("get_weather", {"location": "Bengaluru"})
    assert decision.decision == "ALLOW"
    assert decision.risk == "LOW"
    assert get_weather("")["available"] is False
