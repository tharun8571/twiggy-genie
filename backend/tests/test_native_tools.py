import uuid
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.agent import adk_tools, genie_agent
from app.core.exceptions import AppError
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "update_cart_item",
    "remove_from_cart",
    "clear_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "get_order_timeline",
    "cancel_order",
    "get_weather",
    "get_user_profile",
    "update_user_profile",
}


class _FakeSessionCtx:
    def __init__(self, db: MagicMock) -> None:
        self._db = db

    def __enter__(self) -> MagicMock:
        return self._db

    def __exit__(self, *_args) -> None:
        return None


def _setup_fake_db(monkeypatch: pytest.MonkeyPatch, user: User | None) -> MagicMock:
    db = MagicMock()
    db.get.side_effect = lambda model, pk: user if model is User and user is not None and pk == user.id else None
    monkeypatch.setattr(adk_tools, "get_session_factory", lambda: (lambda: _FakeSessionCtx(db)))
    monkeypatch.setattr(adk_tools, "sync_cache_get", lambda _k: None)
    monkeypatch.setattr(adk_tools, "sync_cache_set", lambda _k, _v, _ttl: None)
    return db


def _make_user(diet: str = "veg", allergens: list[str] | None = None, city: str = "Bengaluru") -> User:
    return User(
        id=uuid.uuid4(),
        name="Test User",
        email="test@example.com",
        city=city,
        diet=diet,
        allergens=allergens or ["peanut"],
        default_budget=Decimal("500.00"),
    )


def _tool_map(user_id: uuid.UUID) -> dict:
    return {fn.__name__: fn for fn in adk_tools.build_native_tools(user_id)}


def test_native_tools_match_mcp_toolset() -> None:
    tools = _tool_map(uuid.uuid4())
    assert set(tools.keys()) == EXPECTED_TOOLS
    assert len(tools) == 15


def test_missing_user_profile_returns_401_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _setup_fake_db(monkeypatch, None)
    tools = _tool_map(uuid.uuid4())
    res = tools["view_cart"]()
    assert res["success"] is False
    assert res["error"]["code"] == "USER_PROFILE_NOT_FOUND"


def test_search_restaurants_uses_user_city(monkeypatch: pytest.MonkeyPatch) -> None:
    user = _make_user(city="Mysuru")
    _setup_fake_db(monkeypatch, user)
    seen: dict = {}

    def _fake_list(_db, **kwargs):
        seen.update(kwargs)
        return [
            Restaurant(
                id="R001",
                name="Spice Route",
                city="Mysuru",
                cuisine="South Indian",
                rating=Decimal("4.6"),
                price_band=2,
                is_open=True,
            )
        ]

    monkeypatch.setattr(adk_tools.restaurant_service, "list_restaurants", _fake_list)
    res = _tool_map(user.id)["search_restaurants"]()
    assert res["success"] is True
    assert seen["city"] == "Mysuru"
    assert res["data"]["count"] == 1
    assert res["data"]["restaurants"][0]["id"] == "R001"


def test_get_menu_annotates_diet_and_allergens(monkeypatch: pytest.MonkeyPatch) -> None:
    user = _make_user(diet="veg", allergens=["peanut"])
    _setup_fake_db(monkeypatch, user)
    rest = Restaurant(id="R001", name="Chaat Hub", city="Bengaluru", cuisine="South Indian", rating=4.5, price_band=1, is_open=True)
    dishes = [
        Dish(id="D1", restaurant_id="R001", name="Masala Dosa", veg_type="veg", jain_friendly=False, spice_level=2, allergens=[], price=Decimal("120"), prep_minutes=15, rating=Decimal("4.5")),
        Dish(id="D2", restaurant_id="R001", name="Peanut Chikki", veg_type="veg", jain_friendly=True, spice_level=0, allergens=["Peanut"], price=Decimal("90"), prep_minutes=5, rating=Decimal("4.2")),
        Dish(id="D3", restaurant_id="R001", name="Chicken 65", veg_type="nonveg", jain_friendly=False, spice_level=4, allergens=[], price=Decimal("260"), prep_minutes=20, rating=Decimal("4.7")),
    ]
    monkeypatch.setattr(adk_tools.restaurant_service, "get_restaurant_or_404", lambda _db, _rid: rest)
    monkeypatch.setattr(adk_tools.restaurant_service, "list_dishes", lambda _db, **_kw: dishes)

    res = _tool_map(user.id)["get_menu"]("R001")
    assert res["success"] is True
    by_id = {d["id"]: d for d in res["data"]["dishes"]}
    assert by_id["D1"]["eligible_for_user"] is True
    assert by_id["D2"]["eligible_for_user"] is False
    assert "peanut" in by_id["D2"]["ineligible_reason"].lower()
    assert by_id["D3"]["eligible_for_user"] is False


def test_add_to_cart_validates_args_and_propagates_guardrail_error(monkeypatch: pytest.MonkeyPatch) -> None:
    user = _make_user()
    _setup_fake_db(monkeypatch, user)
    tools = _tool_map(user.id)

    bad_qty = tools["add_to_cart"]("D0001", -2)
    assert bad_qty["success"] is False
    assert bad_qty["error"]["code"] == "INVALID_TOOL_ARGUMENTS"

    def _raise_allergen(_db, _user, _dish_id, _qty):
        raise AppError(status_code=403, code="ALLERGEN_VIOLATION", message="Contains peanut.")

    monkeypatch.setattr(adk_tools.cart_service, "add_item_to_cart", _raise_allergen)
    blocked = tools["add_to_cart"]("D0002", 1)
    assert blocked["success"] is False
    assert blocked["error"]["code"] == "ALLERGEN_VIOLATION"


def test_clear_cart_requires_confirmation_and_calls_clear_cart(monkeypatch: pytest.MonkeyPatch) -> None:
    user = _make_user()
    _setup_fake_db(monkeypatch, user)
    called = {"count": 0}

    def _fake_clear(_db, u):
        assert u.id == user.id
        called["count"] += 1
        return {"cart_id": "c1", "items": [], "subtotal": 0.0, "total_amount": 0.0}

    monkeypatch.setattr(adk_tools.cart_service, "clear_cart", _fake_clear)
    tools = _tool_map(user.id)

    denied = tools["clear_cart"](confirmed=False)
    assert denied["success"] is False
    assert denied["error"]["code"] == "CONFIRMATION_REQUIRED"
    assert called["count"] == 0

    ok = tools["clear_cart"](confirmed=True)
    assert ok["success"] is True
    assert called["count"] == 1


def test_place_order_validates_confirmation_id_and_approves_high_value(monkeypatch: pytest.MonkeyPatch) -> None:
    user = _make_user()
    db = _setup_fake_db(monkeypatch, user)
    conf_id = uuid.uuid4()
    conf = SimpleNamespace(id=conf_id, user_id=user.id, used_at=None, high_value_approved=False)
    db.get.side_effect = lambda model, pk: user if model is User and pk == user.id else (conf if pk == conf_id else None)
    monkeypatch.setattr(
        adk_tools.order_service,
        "place_order",
        lambda _db, _u, cid, delivery_address=None, address_confirmed=False: {
            "order_id": "o1",
            "confirmation_id": str(cid),
            "delivery_address": delivery_address,
            "address_confirmed": address_confirmed,
        },
    )
    tools = _tool_map(user.id)

    bad = tools["place_order"]("short")
    assert bad["success"] is False
    assert bad["error"]["code"] == "INVALID_TOOL_ARGUMENTS"

    ok = tools["place_order"](str(conf_id), high_value_approved=True)
    assert ok["success"] is True
    assert conf.high_value_approved is True
    assert db.commit.called


def test_track_order_lists_recent_and_resolves_unique_prefix(monkeypatch: pytest.MonkeyPatch) -> None:
    user = _make_user()
    _setup_fake_db(monkeypatch, user)
    oid = uuid.UUID("0a75f87d-1234-4567-89ab-cdef01234567")
    oid2 = uuid.UUID("0a75aaaa-1234-4567-89ab-cdef01234567")
    now = datetime.now(timezone.utc)
    o1 = SimpleNamespace(id=oid, user_id=user.id, status="PREPARING", total_amount=Decimal("409"), estimated_delivery_minutes=35, status_history=[], items=[], created_at=now)
    o2 = SimpleNamespace(id=oid2, user_id=user.id, status="DELIVERED", total_amount=Decimal("200"), estimated_delivery_minutes=30, status_history=[], items=[], created_at=now)

    monkeypatch.setattr(adk_tools.order_service, "list_user_orders", lambda _db, _u: [o1, o2])
    monkeypatch.setattr(
        adk_tools.order_service,
        "get_user_order",
        lambda _db, _u, target: o1 if target == oid else (_ for _ in ()).throw(AppError(404, "ORDER_NOT_FOUND", "Not found")),
    )
    tools = _tool_map(user.id)

    listing = tools["track_order"]()
    assert listing["success"] is True
    assert listing["data"]["count"] == 2

    prefix_ok = tools["track_order"]("0a75f87d")
    assert prefix_ok["success"] is True
    assert prefix_ok["data"]["order_id"] == str(oid)

    ambiguous = tools["track_order"]("0a75")
    assert ambiguous["success"] is False
    assert ambiguous["error"]["code"] == "AMBIGUOUS_ORDER_ID"

    missing = tools["track_order"]("deadbeef")
    assert missing["success"] is False
    assert missing["error"]["code"] == "ORDER_NOT_FOUND"

    too_short = tools["track_order"]("0a")
    assert too_short["success"] is False
    assert too_short["error"]["code"] == "INVALID_ORDER_ID"


def test_after_tool_guard_redacts_nested_secrets() -> None:
    payload = {
        "success": True,
        "data": {
            "dishes": [{"name": "Leak sb_secret_abc123XYZ dish"}],
            "meta": {"url": "postgresql+asyncpg://user:pass@host/db"},
        },
    }
    redacted = genie_agent._after_tool_guard(MagicMock(), {}, MagicMock(), payload)
    assert "sb_secret_" not in redacted["data"]["dishes"][0]["name"]
    assert "[REDACTED]" in redacted["data"]["dishes"][0]["name"]
    assert "pass@" not in redacted["data"]["meta"]["url"]


def test_get_weather_defaults_to_user_city_and_validates(monkeypatch: pytest.MonkeyPatch) -> None:
    user = _make_user(city="Mysuru")
    _setup_fake_db(monkeypatch, user)
    seen: dict = {}

    def _fake_weather(loc: str) -> dict:
        seen["loc"] = loc
        return {"available": True, "location": loc, "temperature_celsius": 24}

    monkeypatch.setattr(adk_tools.weather_service, "get_weather", _fake_weather)
    tools = _tool_map(user.id)

    ok = tools["get_weather"]()
    assert ok["success"] is True
    assert seen["loc"] == "Mysuru"

    bad = tools["get_weather"]("x" * 101)
    assert bad["success"] is False
    assert bad["error"]["code"] == "INVALID_TOOL_ARGUMENTS"


def test_voice_tool_bridge_exposes_get_weather(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.voice import tool_bridge

    names = {d["name"] for d in tool_bridge.VOICE_TOOL_DECLARATIONS}
    assert "get_weather" in names
    assert "get_user_profile" in names
    assert "update_user_profile" in names
    assert "update_cart_item" in names
    assert "remove_from_cart" in names
    assert "end_voice_call" in names
    assert len(names) == 16

    hangup = tool_bridge.execute_voice_tool(MagicMock(), _make_user(), "end_voice_call", {"reason": "bye"})
    assert hangup["success"] is True and hangup["hang_up"] is True

    user = _make_user(city="Chennai")
    monkeypatch.setattr(tool_bridge.weather_service, "get_weather", lambda loc: {"available": True, "location": loc})
    res = tool_bridge.execute_voice_tool(MagicMock(), user, "get_weather", {})
    assert res["success"] is True
    assert res["weather"]["location"] == "Chennai"


def test_build_genie_runner_wires_native_tools_and_callbacks(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_session_service = MagicMock()
    monkeypatch.setattr(genie_agent, "get_session_service", lambda: fake_session_service)
    runner, toolset = genie_agent.build_genie_runner(uuid.uuid4(), memory_context="\nCity: Bengaluru")
    assert toolset is None
    assert len(runner.agent.tools) == 15
    assert runner.agent.before_model_callback is not None
    assert runner.agent.after_model_callback is not None
    assert runner.agent.before_tool_callback is not None
    assert runner.agent.after_tool_callback is not None


def test_profile_tools_edit_only_allowed_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    user = _make_user(diet="veg", allergens=["peanut"], city="Bengaluru")
    _setup_fake_db(monkeypatch, user)
    tools = _tool_map(user.id)

    prof = tools["get_user_profile"]()
    assert prof["success"] is True
    assert prof["data"]["editable_fields"] == ["address", "allergens", "default_budget", "diet", "city"]

    updated = tools["update_user_profile"](
        address="42 Indiranagar, Bengaluru",
        allergens=["Dairy", "peanut"],
        default_budget=850.0,
        diet="jain",
        city="Mumbai",
    )
    assert updated["success"] is True
    assert user.address == "42 Indiranagar, Bengaluru"
    assert user.allergens == ["dairy", "peanut"]
    assert user.default_budget == 850.0
    assert user.diet == "jain"
    assert user.city == "Mumbai"

    bad_diet = tools["update_user_profile"](diet="keto")
    assert bad_diet["success"] is False
    assert bad_diet["error"]["code"] == "INVALID_TOOL_ARGUMENTS"

    empty = tools["update_user_profile"]()
    assert empty["success"] is False
    assert empty["error"]["code"] == "INVALID_TOOL_ARGUMENTS"


def test_build_genie_runner_mcp_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_session_service = MagicMock()
    monkeypatch.setattr(genie_agent, "get_session_service", lambda: fake_session_service)

    with pytest.raises(AppError) as exc:
        genie_agent.build_genie_runner(uuid.uuid4(), tool_mode="mcp")
    assert exc.value.status_code == 401

    runner, toolset = genie_agent.build_genie_runner(uuid.uuid4(), tool_mode="mcp", bearer_token="test-jwt")
    assert toolset is not None
    assert len(runner.agent.tools) == 1
    assert runner.agent.before_tool_callback is not None
    assert runner.agent.after_tool_callback is not None


def test_profile_tools_edit_only_allowed_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    user = _make_user(diet="veg", allergens=["peanut"], city="Bengaluru")
    _setup_fake_db(monkeypatch, user)
    tools = _tool_map(user.id)

    prof = tools["get_user_profile"]()
    assert prof["success"] is True
    assert prof["data"]["editable_fields"] == ["address", "allergens", "default_budget", "diet", "city"]

    updated = tools["update_user_profile"](
        address="42 Indiranagar, Bengaluru",
        allergens=["Dairy", "peanut"],
        default_budget=850.0,
        diet="jain",
        city="Mumbai",
    )
    assert updated["success"] is True
    assert user.address == "42 Indiranagar, Bengaluru"
    assert user.allergens == ["dairy", "peanut"]
    assert user.default_budget == 850.0
    assert user.diet == "jain"
    assert user.city == "Mumbai"

    bad_diet = tools["update_user_profile"](diet="keto")
    assert bad_diet["success"] is False
    assert bad_diet["error"]["code"] == "INVALID_TOOL_ARGUMENTS"

    empty = tools["update_user_profile"]()
    assert empty["success"] is False
    assert empty["error"]["code"] == "INVALID_TOOL_ARGUMENTS"
