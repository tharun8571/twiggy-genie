import uuid
from typing import Any
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.guardrails.tool_gateway import validate_tool_call
from app.models.user import User
from app.services import cart_service, order_service, restaurant_service, user_service, weather_service
from app.services.dietary_service import is_dish_allowed_for_diet, normalize_allergens

VOICE_TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "search_restaurants",
        "description": "Search restaurants by city, cuisine, minimum rating, max price band, and open status.",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {"type": "string"},
                "cuisine": {"type": "string"},
                "dish_query": {"type": "string"},
                "min_rating": {"type": "number"},
                "max_price_band": {"type": "integer"},
                "open_now": {"type": "boolean"},
                "limit": {"type": "integer"},
            },
        },
    },
    {
        "name": "get_menu",
        "description": "Get menu dishes for a restaurant_id, annotated with the user's dietary/allergen eligibility.",
        "parameters": {
            "type": "object",
            "properties": {
                "restaurant_id": {"type": "string"},
                "search": {"type": "string"},
                "veg_type": {"type": "string"},
                "jain_friendly": {"type": "boolean"},
                "max_price": {"type": "number"},
                "limit": {"type": "integer"},
            },
            "required": ["restaurant_id"],
        },
    },
    {
        "name": "add_to_cart",
        "description": "Add a dish to the user's cart.",
        "parameters": {
            "type": "object",
            "properties": {
                "dish_id": {"type": "string"},
                "quantity": {"type": "integer"},
            },
            "required": ["dish_id", "quantity"],
        },
    },
    {
        "name": "update_cart_item",
        "description": "Update the quantity of one item in the user's cart.",
        "parameters": {
            "type": "object",
            "properties": {"item_id": {"type": "string"}, "quantity": {"type": "integer"}},
            "required": ["item_id", "quantity"],
        },
    },
    {
        "name": "remove_from_cart",
        "description": "Remove one item from the user's cart without clearing other items.",
        "parameters": {
            "type": "object",
            "properties": {"item_id": {"type": "string"}},
            "required": ["item_id"],
        },
    },
    {
        "name": "view_cart",
        "description": "View the user's current cart.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "clear_cart",
        "description": "Clear all items from the user's cart. Requires explicit user permission (confirmed=true).",
        "parameters": {
            "type": "object",
            "properties": {"confirmed": {"type": "boolean"}},
            "required": ["confirmed"],
        },
    },
    {
        "name": "preview_order",
        "description": "Validate cart, calculate delivery ETA, include delivery_address, and generate a confirmation_id.",
        "parameters": {
            "type": "object",
            "properties": {
                "delivery_address": {"type": "string"},
                "high_value_approved": {"type": "boolean"},
            },
        },
    },
    {
        "name": "place_order",
        "description": "Place an order using a valid confirmation_id after explicit user confirmation of BOTH the order and delivery address.",
        "parameters": {
            "type": "object",
            "properties": {
                "confirmation_id": {"type": "string"},
                "delivery_address": {"type": "string"},
                "high_value_approved": {"type": "boolean"},
                "address_confirmed": {"type": "boolean"},
            },
            "required": ["confirmation_id"],
        },
    },
    {
        "name": "track_order",
        "description": "Track a specific order by order_id, or omit order_id to get the user's recent/past orders.",
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
        },
    },
    {
        "name": "get_order_timeline",
        "description": "Get chronological tracking timeline for an order by order_id.",
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}, "limit": {"type": "integer"}},
            "required": ["order_id"],
        },
    },
    {
        "name": "cancel_order",
        "description": "Cancel an eligible order by order_id.",
        "parameters": {
            "type": "object",
            "properties": {"order_id": {"type": "string"}},
            "required": ["order_id"],
        },
    },
    {
        "name": "get_weather",
        "description": "Fetch current weather for a city (defaults to user's saved city) for weather-based food recommendations.",
        "parameters": {
            "type": "object",
            "properties": {"location": {"type": "string"}},
        },
    },
    {
        "name": "get_user_profile",
        "description": "View the authenticated user's saved delivery address, allergens, default budget, and diet.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "name": "update_user_profile",
        "description": "Update ONLY address, allergens, default_budget, diet (veg/jain/eggetarian/nonveg), or city. Call ONLY when explicitly requested by the user.",
        "parameters": {
            "type": "object",
            "properties": {
                "address": {"type": "string"},
                "allergens": {"type": "array", "items": {"type": "string"}},
                "default_budget": {"type": "number"},
                "diet": {"type": "string", "enum": ["veg", "jain", "eggetarian", "nonveg"]},
                "city": {"type": "string"},
            },
        },
    },
    {
        "name": "end_voice_call",
        "description": "Hang up and close the live voice call when the user asks to cut the call, hang up, stop voice, disconnect, or says goodbye.",
        "parameters": {
            "type": "object",
            "properties": {"reason": {"type": "string"}},
        },
    },
]


def execute_voice_tool(db: Session, user: User, name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Execute one of the 8 Commerce tools for the authenticated voice user."""
    try:
        args = validate_tool_call(name, args)
        if name == "search_restaurants":
            rows = restaurant_service.list_restaurants(
                db,
                city=args.get("city") or user.city,
                cuisine=args.get("cuisine"),
                dish_query=args.get("dish_query"),
                min_rating=args.get("min_rating"),
                max_price_band=args.get("max_price_band"),
                open_only=args.get("open_now", True),
                limit=min(max(1, int(args.get("limit", 10))), 50),
            )
            return {
                "success": True,
                "restaurants": [
                    {
                        "id": r.id,
                        "name": r.name,
                        "city": r.city,
                        "cuisine": r.cuisine,
                        "rating": float(r.rating) if r.rating is not None else None,
                        "is_open": r.is_open,
                    }
                    for r in rows
                ],
            }

        if name == "get_menu":
            rest = restaurant_service.get_restaurant_or_404(db, args["restaurant_id"])
            dishes = restaurant_service.list_dishes(
                db,
                restaurant_id=rest.id,
                q=args.get("search"),
                veg_type=args.get("veg_type"),
                jain_friendly=args.get("jain_friendly"),
                max_price=args.get("max_price"),
                limit=min(max(1, int(args.get("limit", 25))), 50),
            )
            user_allergens = normalize_allergens(user.allergens)
            out = []
            for d in dishes:
                ok, reason = is_dish_allowed_for_diet(d, user.diet)
                matched = sorted(user_allergens & normalize_allergens(d.allergens))
                out.append(
                    {
                        "id": d.id,
                        "name": d.name,
                        "price": float(d.price),
                        "veg_type": d.veg_type,
                        "eligible": ok and not matched,
                        "reason": reason or (f"Allergens: {', '.join(matched)}" if matched else None),
                    }
                )
            return {"success": True, "restaurant": rest.name, "restaurant_id": rest.id, "dishes": out}

        if name == "add_to_cart":
            return {"success": True, "cart": cart_service.add_item_to_cart(db, user, args["dish_id"], int(args.get("quantity", 1)))}

        if name == "update_cart_item":
            return {"success": True, "cart": cart_service.update_cart_item(db, user, uuid.UUID(args["item_id"]), int(args["quantity"]))}

        if name == "remove_from_cart":
            return {"success": True, "cart": cart_service.remove_cart_item(db, user, uuid.UUID(args["item_id"]))}

        if name == "view_cart":
            cart = cart_service.get_or_create_active_cart(db, user.id)
            return {"success": True, "cart": cart_service.build_cart_response(db, cart)}

        if name == "clear_cart":
            return {"success": True, "cart": cart_service.clear_cart(db, user)}

        if name == "preview_order":
            return {
                "success": True,
                "preview": order_service.preview_order(
                    db,
                    user,
                    bool(args.get("high_value_approved", False)),
                    delivery_address=args.get("delivery_address"),
                ),
            }

        if name == "place_order":
            conf_id = uuid.UUID(args["confirmation_id"])
            if args.get("high_value_approved"):
                from app.models.order_confirmation import OrderConfirmation
                conf = db.get(OrderConfirmation, conf_id)
                if conf and conf.user_id == user.id:
                    conf.high_value_approved = True
                    db.commit()
            return {
                "success": True,
                "order": order_service.place_order(
                    db,
                    user,
                    conf_id,
                    delivery_address=args.get("delivery_address"),
                    address_confirmed=bool(args.get("address_confirmed", False)),
                ),
            }

        if name == "track_order":
            raw_id = (args.get("order_id") or "").strip()
            if not raw_id:
                orders = order_service.list_user_orders(db, user)[:5]
                return {
                    "success": True,
                    "orders": [
                        {
                            "order_id": str(x.id),
                            "status": x.status,
                            "total_amount": float(x.total_amount),
                            "eta_minutes": x.estimated_delivery_minutes,
                            "created_at": x.created_at.isoformat(),
                        }
                        for x in orders
                    ],
                }
            try:
                o = order_service.get_user_order(db, user, uuid.UUID(raw_id))
            except ValueError:
                orders = order_service.list_user_orders(db, user)
                o = next((x for x in orders if str(x.id).startswith(raw_id.lower())), orders[0] if orders else None)
                if not o:
                    raise AppError(status_code=404, code="ORDER_NOT_FOUND", message="No orders found.")
            return {"success": True, "order_id": str(o.id), "status": o.status, "eta_minutes": o.estimated_delivery_minutes}

        if name == "get_order_timeline":
            raw_id = (args.get("order_id") or "").strip()
            try:
                o = order_service.get_user_order(db, user, uuid.UUID(raw_id))
            except ValueError:
                orders = order_service.list_user_orders(db, user)
                o = next((x for x in orders if str(x.id).startswith(raw_id.lower())), orders[0] if orders else None)
                if not o:
                    raise AppError(status_code=404, code="ORDER_NOT_FOUND", message="No orders found.")
            events = order_service.build_order_timeline(o, limit=min(max(1, int(args.get("limit", 50))), 100))
            return {"success": True, "order_id": str(o.id), "status": o.status, "events": events}

        if name == "cancel_order":
            o = order_service.cancel_user_order(db, user, uuid.UUID(args["order_id"]))
            return {"success": True, "order_id": str(o.id), "status": o.status}

        if name == "get_weather":
            target_location = (args.get("location") or user.city or "").strip()
            return {"success": True, "weather": weather_service.get_weather(target_location)}

        if name == "get_user_profile":
            return {"success": True, "profile": user_service.get_profile_snapshot(user)}

        if name == "update_user_profile":
            return {
                "success": True,
                "profile": user_service.update_allowed_profile_fields(
                    db,
                    user,
                    address=args.get("address"),
                    allergens=args.get("allergens"),
                    default_budget=args.get("default_budget"),
                    diet=args.get("diet"),
                    city=args.get("city"),
                ),
            }

        if name == "end_voice_call":
            return {"success": True, "hang_up": True, "reason": args.get("reason") or "user_requested"}

        raise AppError(status_code=400, code="UNKNOWN_TOOL", message=f"Tool '{name}' is not allowed.")
    except ValueError:
        return {
            "success": False,
            "error": {"code": "INVALID_UUID", "message": "Invalid ID format. Please use the full UUID."},
        }
    except AppError as exc:
        return {"success": False, "error": {"code": exc.code, "message": exc.message, "details": exc.details}}
