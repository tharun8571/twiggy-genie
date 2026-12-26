import json
from typing import Any

MAX_MENU_CARDS = 6
MAX_RESTAURANT_CARDS = 6


def _unwrap_tool_response(response: Any) -> dict[str, Any] | None:
    """Normalize native and FastMCP/ADK-wrapped tool responses to {success, data}."""
    if isinstance(response, str):
        try:
            response = json.loads(response)
        except (ValueError, TypeError):
            return None
    if not isinstance(response, dict):
        return None
    if response.get("success") is True and isinstance(response.get("data"), dict):
        return response
    if isinstance(response.get("structuredContent"), dict):
        inner = _unwrap_tool_response(response["structuredContent"])
        if inner:
            return inner
    if isinstance(response.get("result"), dict):
        inner = _unwrap_tool_response(response["result"])
        if inner:
            return inner
    content = response.get("content")
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and isinstance(item.get("text"), str):
                inner = _unwrap_tool_response(item["text"])
                if inner:
                    return inner
    return None


def extract_food_card_group(tool_name: str, response: Any) -> dict[str, Any] | None:
    """Extract verified, compact structured UI cards from authoritative tool responses.

    Never invents image URLs or parses free-form LLM text; only maps verified records
    from successful tool outputs.
    """
    unwrapped = _unwrap_tool_response(response)
    if not unwrapped:
        return None
    data = unwrapped["data"]

    if tool_name == "search_restaurants":
        raw_rests = data.get("restaurants") or []
        if not raw_rests:
            return None
        items = [
            {
                "id": r.get("id"),
                "name": r.get("name", r.get("id")),
                "city": r.get("city"),
                "cuisine": r.get("cuisine"),
                "rating": float(r["rating"]) if r.get("rating") is not None else None,
                "price_band": r.get("price_band"),
                "is_open": bool(r.get("is_open", True)),
            }
            for r in raw_rests[:MAX_RESTAURANT_CARDS]
            if r.get("id")
        ]
        if not items:
            return None
        return {
            "kind": "restaurants",
            "title": f"Restaurants ({len(items)})",
            "items": items,
        }

    if tool_name == "get_menu":
        rest = data.get("restaurant") or {}
        raw_dishes = data.get("dishes") or []
        if not raw_dishes:
            return None
        eligible = [d for d in raw_dishes if d.get("eligible_for_user") is True]
        chosen = (eligible or raw_dishes)[:MAX_MENU_CARDS]
        seen: set[str] = set()
        items = []
        for d in chosen:
            did = d.get("id")
            if not did or did in seen:
                continue
            seen.add(did)
            items.append(
                {
                    "dish_id": did,
                    "name": d.get("name", did),
                    "price": float(d.get("price", 0)),
                    "veg_type": d.get("veg_type"),
                    "jain_friendly": bool(d.get("jain_friendly", False)),
                    "spice_level": d.get("spice_level"),
                    "allergens": d.get("allergens") or [],
                    "prep_minutes": d.get("prep_minutes"),
                    "rating": float(d["rating"]) if d.get("rating") is not None else None,
                    "restaurant_id": d.get("restaurant_id") or rest.get("id"),
                    "restaurant_name": rest.get("name"),
                    "eligible": bool(d.get("eligible_for_user", True)),
                    "ineligible_reason": d.get("ineligible_reason"),
                }
            )
        if not items:
            return None
        return {
            "kind": "menu",
            "title": rest.get("name") or "Menu",
            "restaurant_id": rest.get("id"),
            "restaurant_name": rest.get("name"),
            "items": items,
        }

    if tool_name == "view_cart":
        raw_items = data.get("items") or []
        if not raw_items:
            return None
        rest = data.get("restaurant") or {}
        items = [
            {
                "dish_id": i.get("dish_id"),
                "name": i.get("dish_name") or i.get("dish_id"),
                "price": float(i.get("unit_price", 0)),
                "quantity": int(i.get("quantity", 1)),
                "item_total": float(i.get("item_total", 0)),
                "restaurant_id": i.get("restaurant_id") or rest.get("id"),
                "restaurant_name": i.get("restaurant_name") or rest.get("name"),
            }
            for i in raw_items
            if i.get("dish_id")
        ]
        if not items:
            return None
        return {
            "kind": "cart",
            "title": rest.get("name") or "Your Cart",
            "restaurant_id": rest.get("id"),
            "restaurant_name": rest.get("name"),
            "total_amount": float(data.get("total_amount", data.get("subtotal", 0))),
            "items": items,
        }

    if tool_name == "preview_order":
        raw_items = data.get("items") or []
        if not raw_items:
            return None
        rest = data.get("restaurant") or {}
        delivery_est = data.get("delivery_estimate") or {}
        items = [
            {
                "dish_id": i.get("dish_id"),
                "name": i.get("name") or i.get("dish_id"),
                "price": float(i.get("unit_price", 0)),
                "quantity": int(i.get("quantity", 1)),
                "item_total": float(i.get("item_total", 0)),
                "restaurant_id": i.get("restaurant_id") or rest.get("id"),
                "restaurant_name": i.get("restaurant_name") or rest.get("name"),
            }
            for i in raw_items
            if i.get("dish_id")
        ]
        if not items:
            return None
        return {
            "kind": "order_preview",
            "title": f"Order Preview · {rest.get('name')}" if rest.get("name") else "Order Preview",
            "confirmation_id": data.get("confirmation_id"),
            "expires_at": data.get("expires_at"),
            "requires_high_value_approval": bool(data.get("requires_high_value_approval", False)),
            "budget_exceeded": bool(data.get("budget_exceeded", False)),
            "user_budget": float(data["user_budget"]) if data.get("user_budget") is not None else None,
            "restaurant_id": rest.get("id"),
            "restaurant_name": rest.get("name"),
            "total_amount": float(data.get("total_amount", data.get("subtotal", 0))),
            "eta_minutes": delivery_est.get("estimated_delivery_minutes"),
            "delivery_address": data.get("delivery_address"),
            "address_missing": bool(data.get("address_missing", False)),
            "requires_address_confirmation": bool(data.get("requires_address_confirmation", True)),
            "items": items,
        }

    if tool_name == "place_order":
        raw_items = data.get("items") or []
        if not raw_items:
            return None
        rest = data.get("restaurant") or {}
        items = [
            {
                "dish_id": i.get("dish_id"),
                "name": i.get("name") or i.get("dish_id"),
                "price": float(i.get("unit_price", 0)),
                "quantity": int(i.get("quantity", 1)),
                "item_total": float(i.get("unit_price", 0)) * int(i.get("quantity", 1)),
                "restaurant_id": i.get("restaurant_id") or rest.get("id"),
                "restaurant_name": i.get("restaurant_name") or rest.get("name"),
            }
            for i in raw_items
            if i.get("dish_id")
        ]
        if not items:
            return None
        return {
            "kind": "order_confirmation",
            "title": f"Order Confirmed · {rest.get('name')}" if rest.get("name") else "Order Confirmed",
            "order_id": data.get("order_id"),
            "status": data.get("status"),
            "restaurant_id": rest.get("id"),
            "restaurant_name": rest.get("name"),
            "total_amount": float(data.get("total_amount", 0)),
            "eta_minutes": data.get("estimated_delivery_minutes"),
            "delivery_address": data.get("delivery_address"),
            "items": items,
        }

    if tool_name == "track_order":
        if "orders" in data and isinstance(data["orders"], list):
            orders = data["orders"][:6]
            if not orders:
                return None
            return {
                "kind": "order_tracking",
                "title": "Recent Orders",
                "orders": [
                    {
                        "order_id": o.get("order_id"),
                        "status": o.get("status"),
                        "total_amount": float(o.get("total_amount", 0)),
                        "eta_minutes": o.get("estimated_delivery_minutes"),
                        "created_at": o.get("created_at"),
                    }
                    for o in orders
                    if o.get("order_id")
                ],
                "items": [],
            }
        if not data.get("order_id"):
            return None
        return {
            "kind": "order_tracking",
            "title": f"Order #{str(data['order_id'])[:8]}",
            "order_id": data.get("order_id"),
            "status": data.get("status"),
            "total_amount": float(data.get("total_amount", 0)),
            "eta_minutes": data.get("estimated_delivery_minutes"),
            "items": [
                {
                    "dish_id": i.get("dish_id"),
                    "name": i.get("dish_id"),
                    "price": float(i.get("unit_price", 0)),
                    "quantity": int(i.get("quantity", 1)),
                }
                for i in (data.get("items") or [])
                if i.get("dish_id")
            ],
        }

    if tool_name == "get_order_timeline":
        events = data.get("events") or []
        if not events:
            return None
        return {
            "kind": "order_timeline",
            "title": f"Timeline · #{str(data.get('order_id', ''))[:8]}",
            "order_id": data.get("order_id"),
            "status": data.get("status"),
            "events": [
                {
                    "event_id": e.get("event_id"),
                    "status": e.get("new_status"),
                    "message": e.get("message"),
                    "created_at": e.get("created_at"),
                    "demo_mode": bool(e.get("demo_mode", False)),
                }
                for e in events
            ],
            "items": [],
        }

    if tool_name == "cancel_order":
        if not data.get("order_id"):
            return None
        return {
            "kind": "order_cancelled",
            "title": f"Order Cancelled · #{str(data['order_id'])[:8]}",
            "order_id": data.get("order_id"),
            "status": data.get("status", "CANCELLED"),
            "reason": data.get("reason"),
            "items": [],
        }

    if tool_name == "get_weather":
        if not data.get("available"):
            return None
        return {
            "kind": "weather",
            "title": f"Weather · {data.get('location') or 'Local'}",
            "location": data.get("location"),
            "temperature_celsius": data.get("temperature_celsius"),
            "humidity": data.get("humidity"),
            "weather_code": data.get("weather_code"),
            "items": [],
        }

    return None


def extract_voice_card_group(tool_name: str, voice_result: Any) -> dict[str, Any] | None:
    """Normalize flat voice tool_bridge responses and delegate to extract_food_card_group."""
    if not isinstance(voice_result, dict) or voice_result.get("success") is not True:
        return None

    if tool_name == "search_restaurants":
        return extract_food_card_group(tool_name, {"success": True, "data": {"restaurants": voice_result.get("restaurants") or []}})

    if tool_name == "get_menu":
        rest_val = voice_result.get("restaurant")
        rest_id = voice_result.get("restaurant_id")
        rest_obj = rest_val if isinstance(rest_val, dict) else {"id": rest_id, "name": rest_val}
        dishes = [
            {
                "id": d.get("id"),
                "restaurant_id": d.get("restaurant_id") or rest_obj.get("id"),
                "name": d.get("name"),
                "price": d.get("price", 0),
                "veg_type": d.get("veg_type"),
                "eligible_for_user": d.get("eligible", True),
                "ineligible_reason": d.get("reason"),
            }
            for d in (voice_result.get("dishes") or [])
        ]
        return extract_food_card_group(tool_name, {"success": True, "data": {"restaurant": rest_obj, "dishes": dishes}})

    if tool_name == "view_cart":
        return extract_food_card_group(tool_name, {"success": True, "data": voice_result.get("cart") or {}})

    if tool_name == "preview_order":
        return extract_food_card_group(tool_name, {"success": True, "data": voice_result.get("preview") or {}})

    if tool_name == "place_order":
        return extract_food_card_group(tool_name, {"success": True, "data": voice_result.get("order") or {}})

    if tool_name == "track_order":
        if "orders" in voice_result:
            orders = [
                {
                    "order_id": o.get("order_id"),
                    "status": o.get("status"),
                    "total_amount": o.get("total_amount", 0),
                    "estimated_delivery_minutes": o.get("eta_minutes"),
                    "created_at": o.get("created_at"),
                }
                for o in (voice_result.get("orders") or [])
            ]
            return extract_food_card_group(tool_name, {"success": True, "data": {"orders": orders}})
        return extract_food_card_group(
            tool_name,
            {
                "success": True,
                "data": {
                    "order_id": voice_result.get("order_id"),
                    "status": voice_result.get("status"),
                    "estimated_delivery_minutes": voice_result.get("eta_minutes"),
                    "total_amount": voice_result.get("total_amount", 0),
                    "items": voice_result.get("items") or [],
                },
            },
        )

    if tool_name == "get_order_timeline":
        return extract_food_card_group(
            tool_name,
            {
                "success": True,
                "data": {
                    "order_id": voice_result.get("order_id"),
                    "status": voice_result.get("status"),
                    "events": voice_result.get("events") or [],
                },
            },
        )

    if tool_name == "cancel_order":
        return extract_food_card_group(
            tool_name,
            {
                "success": True,
                "data": {
                    "order_id": voice_result.get("order_id"),
                    "status": voice_result.get("status", "CANCELLED"),
                    "reason": voice_result.get("reason"),
                },
            },
        )

    if tool_name == "get_weather":
        return extract_food_card_group(tool_name, {"success": True, "data": voice_result.get("weather") or {}})

    return None
