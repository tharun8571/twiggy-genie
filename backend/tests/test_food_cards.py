from app.services.food_cards import MAX_MENU_CARDS, extract_food_card_group


def test_get_menu_prefers_eligible_and_caps_count() -> None:
    dishes = [
        {"id": f"D{i}", "restaurant_id": "R001", "name": f"Dish {i}", "price": 100 + i, "veg_type": "veg", "eligible_for_user": i % 2 == 0}
        for i in range(16)
    ]
    res = extract_food_card_group("get_menu", {"success": True, "data": {"restaurant": {"id": "R001", "name": "Chaat Hub"}, "dishes": dishes}})
    assert res is not None
    assert res["kind"] == "menu"
    assert res["restaurant_name"] == "Chaat Hub"
    assert len(res["items"]) == MAX_MENU_CARDS
    assert all(item["eligible"] is True for item in res["items"])


def test_get_menu_deduplicates_dish_ids() -> None:
    dishes = [
        {"id": "D1", "name": "Masala Dosa", "price": 120, "veg_type": "veg", "eligible_for_user": True},
        {"id": "D1", "name": "Masala Dosa", "price": 120, "veg_type": "veg", "eligible_for_user": True},
    ]
    res = extract_food_card_group("get_menu", {"success": True, "data": {"restaurant": {"id": "R001", "name": "Test"}, "dishes": dishes}})
    assert res is not None
    assert len(res["items"]) == 1


def test_view_cart_and_empty_cart() -> None:
    assert extract_food_card_group("view_cart", {"success": True, "data": {"items": []}}) is None
    res = extract_food_card_group(
        "view_cart",
        {
            "success": True,
            "data": {
                "restaurant": {"id": "R001", "name": "Spice Hub"},
                "items": [{"dish_id": "D1", "dish_name": "Paneer Tikka", "unit_price": 220, "quantity": 2, "item_total": 440}],
                "total_amount": 440,
            },
        },
    )
    assert res is not None
    assert res["kind"] == "cart"
    assert res["items"][0]["quantity"] == 2
    assert res["total_amount"] == 440.0


def test_preview_and_place_order_cards() -> None:
    preview = extract_food_card_group(
        "preview_order",
        {
            "success": True,
            "data": {
                "restaurant": {"id": "R001", "name": "Spice Hub"},
                "items": [{"dish_id": "D1", "name": "Veg Biryani", "unit_price": 180, "quantity": 1, "item_total": 180}],
                "total_amount": 180,
                "delivery_estimate": {"estimated_delivery_minutes": 32},
            },
        },
    )
    assert preview is not None
    assert preview["kind"] == "order_preview"
    assert preview["eta_minutes"] == 32

    placed = extract_food_card_group(
        "place_order",
        {
            "success": True,
            "data": {
                "order_id": "ord-123",
                "status": "PLACED",
                "restaurant": {"id": "R001", "name": "Spice Hub"},
                "items": [{"dish_id": "D1", "name": "Veg Biryani", "unit_price": 180, "quantity": 1}],
                "total_amount": 180,
                "estimated_delivery_minutes": 32,
            },
        },
    )
    assert placed is not None
    assert placed["kind"] == "order_confirmation"
    assert placed["order_id"] == "ord-123"


def test_ignores_errors_and_non_food_tools() -> None:
    assert extract_food_card_group("get_menu", {"success": False, "error": {"code": "NOT_FOUND"}}) is None
    assert extract_food_card_group("clear_cart", {"success": True, "data": {"items": []}}) is None
    assert extract_food_card_group("get_weather", {"success": True, "data": {"available": False}}) is None


def test_structured_restaurants_tracking_timeline_cancel_weather() -> None:
    rests = extract_food_card_group(
        "search_restaurants",
        {
            "success": True,
            "data": {
                "restaurants": [
                    {"id": "R001", "name": "Chaat Hub", "city": "Mumbai", "cuisine": "Street Food", "rating": 4.6, "price_band": 1, "is_open": True}
                ]
            },
        },
    )
    assert rests is not None
    assert rests["kind"] == "restaurants"
    assert rests["items"][0]["name"] == "Chaat Hub"

    recent = extract_food_card_group(
        "track_order",
        {
            "success": True,
            "data": {"orders": [{"order_id": "ord-1", "status": "PREPARING", "total_amount": 350, "estimated_delivery_minutes": 25}]},
        },
    )
    assert recent is not None
    assert recent["kind"] == "order_tracking"
    assert len(recent["orders"]) == 1

    single = extract_food_card_group(
        "track_order",
        {"success": True, "data": {"order_id": "ord-12345678", "status": "OUT_FOR_DELIVERY", "total_amount": 350, "estimated_delivery_minutes": 10, "items": []}},
    )
    assert single is not None
    assert single["kind"] == "order_tracking"
    assert single["status"] == "OUT_FOR_DELIVERY"

    timeline = extract_food_card_group(
        "get_order_timeline",
        {"success": True, "data": {"order_id": "ord-12345678", "status": "PREPARING", "events": [{"event_id": "e1", "new_status": "PLACED", "message": "Order placed", "created_at": "2026-12-25T10:00:00+00:00", "demo_mode": True}]}},
    )
    assert timeline is not None
    assert timeline["kind"] == "order_timeline"
    assert timeline["events"][0]["demo_mode"] is True

    cancelled = extract_food_card_group(
        "cancel_order",
        {"success": True, "data": {"order_id": "ord-12345678", "status": "CANCELLED", "reason": "Test cancel"}},
    )
    assert cancelled is not None
    assert cancelled["kind"] == "order_cancelled"
    assert cancelled["reason"] == "Test cancel"

    weather = extract_food_card_group(
        "get_weather",
        {"success": True, "data": {"available": True, "location": "Mumbai", "temperature_celsius": 29, "humidity": 72, "weather_code": 2}},
    )
    assert weather is not None
    assert weather["kind"] == "weather"
    assert weather["temperature_celsius"] == 29


def test_voice_card_normalization() -> None:
    from app.services.food_cards import extract_voice_card_group

    menu = extract_voice_card_group(
        "get_menu",
        {
            "success": True,
            "restaurant": "Urban Point 115",
            "restaurant_id": "R115",
            "dishes": [{"id": "D001", "name": "Veg Hakka Noodles", "price": 220, "veg_type": "veg", "eligible": True, "reason": None}],
        },
    )
    assert menu is not None
    assert menu["kind"] == "menu"
    assert menu["restaurant_id"] == "R115"
    assert menu["items"][0]["dish_id"] == "D001"

    weather = extract_voice_card_group(
        "get_weather",
        {"success": True, "weather": {"available": True, "location": "Mumbai", "temperature_celsius": 28, "humidity": 75}},
    )
    assert weather is not None
    assert weather["kind"] == "weather"
    assert weather["location"] == "Mumbai"

    assert extract_voice_card_group("get_menu", {"success": False, "error": {"code": "NOT_FOUND"}}) is None
