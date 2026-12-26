import uuid
from typing import Any

from langsmith import traceable
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.exceptions import AppError
from app.guardrails.tool_gateway import validate_tool_call
from app.models.order import Order
from app.models.order_confirmation import OrderConfirmation
from app.models.user import User
from app.services import cart_service, order_service, restaurant_service, user_service, weather_service
from app.services.cache_service import make_query_hash, sync_cache_get, sync_cache_set
from app.services.dietary_service import is_dish_allowed_for_diet, normalize_allergens


def _ok(data: Any) -> dict:
    return {"success": True, "data": data}


def _err(exc: AppError) -> dict:
    return {"success": False, "error": {"code": exc.code, "message": exc.message, "details": exc.details}}


def _resolve_order(db: Session, user: User, raw_order_id: str) -> Order:
    """Resolve an order by full UUID or unambiguous short UUID prefix owned by user."""
    cleaned = raw_order_id.strip()
    if not cleaned:
        raise AppError(status_code=400, code="INVALID_ORDER_ID", message="Order ID is required.")
    try:
        return order_service.get_user_order(db, user, uuid.UUID(cleaned))
    except ValueError:
        if len(cleaned) < 4:
            raise AppError(
                status_code=400,
                code="INVALID_ORDER_ID",
                message="Invalid order_id. Please provide the full UUID or at least the first 4 characters.",
            )
        prefix = cleaned.lower()
        matches = [o for o in order_service.list_user_orders(db, user) if str(o.id).lower().startswith(prefix)]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise AppError(
                status_code=400,
                code="AMBIGUOUS_ORDER_ID",
                message="Multiple orders match that prefix. Please provide the full order UUID.",
            )
        raise AppError(status_code=404, code="ORDER_NOT_FOUND", message="Order not found.")


def build_native_tools(user_id: uuid.UUID | str) -> list:
    """Build in-process ADK tools bound to an already-authenticated user's UUID.

    Mirrors all 10 FastMCP tools in app.mcp.server without HTTP/MCP round-trip overhead,
    while keeping full pre-tool validation, dietary/allergen enforcement, ownership checks,
    and Redis caching.
    """
    owner_id = user_id if isinstance(user_id, uuid.UUID) else uuid.UUID(user_id)

    def _get_user(db: Session) -> User:
        user = db.get(User, owner_id)
        if not user:
            raise AppError(
                status_code=401,
                code="USER_PROFILE_NOT_FOUND",
                message="Authenticated user profile not found.",
            )
        return user

    @traceable(run_type="tool")
    def search_restaurants(
        city: str | None = None,
        cuisine: str | None = None,
        dish_query: str | None = None,
        min_rating: float | None = None,
        max_price_band: int | None = None,
        open_now: bool = True,
        limit: int = 10,
    ) -> dict:
        """Search restaurants using city, cuisine, dish_query (e.g. 'biryani', 'fried rice'), rating, price band, and open status."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call(
                    "search_restaurants",
                    {
                        "city": city,
                        "cuisine": cuisine,
                        "dish_query": dish_query,
                        "min_rating": min_rating,
                        "max_price_band": max_price_band,
                        "open_now": open_now,
                        "limit": limit,
                    },
                )
                user = _get_user(db)
                target_city = args["city"] or user.city
                safe_limit = min(max(1, int(args["limit"])), 50)
                cache_key = (
                    f"twiggy:cache:v1:restaurants:"
                    f"{make_query_hash({'city': target_city, 'cuisine': args['cuisine'], 'dish_query': args['dish_query'], 'min_rating': args['min_rating'], 'max_price_band': args['max_price_band'], 'open_now': args['open_now'], 'limit': safe_limit})}"
                )
                cached = sync_cache_get(cache_key)
                if cached is not None:
                    return _ok(cached)

                rows = restaurant_service.list_restaurants(
                    db,
                    city=target_city,
                    cuisine=args["cuisine"],
                    dish_query=args["dish_query"],
                    min_rating=args["min_rating"],
                    max_price_band=args["max_price_band"],
                    open_only=args["open_now"],
                    limit=safe_limit,
                )
                payload = {
                    "restaurants": [
                        {
                            "id": r.id,
                            "name": r.name,
                            "city": r.city,
                            "cuisine": r.cuisine,
                            "rating": float(r.rating) if r.rating is not None else None,
                            "price_band": r.price_band,
                            "is_open": r.is_open,
                        }
                        for r in rows
                    ],
                    "count": len(rows),
                }
                sync_cache_set(cache_key, payload, get_settings().REDIS_RESTAURANT_CACHE_TTL)
                return _ok(payload)
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def get_menu(
        restaurant_id: str,
        search: str | None = None,
        veg_type: str | None = None,
        jain_friendly: bool | None = None,
        max_price: float | None = None,
        limit: int = 50,
    ) -> dict:
        """Retrieve the menu for a selected restaurant, annotated with the user's dietary/allergen eligibility."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call(
                    "get_menu",
                    {
                        "restaurant_id": restaurant_id,
                        "search": search,
                        "veg_type": veg_type,
                        "jain_friendly": jain_friendly,
                        "max_price": max_price,
                        "limit": limit,
                    },
                )
                user = _get_user(db)
                rest = restaurant_service.get_restaurant_or_404(db, args["restaurant_id"])
                safe_limit = min(max(1, int(args["limit"])), 100)
                dishes = restaurant_service.list_dishes(
                    db,
                    restaurant_id=rest.id,
                    q=args["search"],
                    veg_type=args["veg_type"],
                    jain_friendly=args["jain_friendly"],
                    max_price=args["max_price"],
                    limit=safe_limit,
                )
                user_allergens = normalize_allergens(user.allergens)
                items = []
                for d in dishes:
                    diet_ok, diet_reason = is_dish_allowed_for_diet(d, user.diet)
                    matched = sorted(user_allergens & normalize_allergens(d.allergens))
                    eligible = diet_ok and not matched
                    reason = diet_reason or (f"Contains allergen(s): {', '.join(matched)}" if matched else None)
                    items.append(
                        {
                            "id": d.id,
                            "restaurant_id": d.restaurant_id,
                            "name": d.name,
                            "veg_type": d.veg_type,
                            "jain_friendly": d.jain_friendly,
                            "spice_level": d.spice_level,
                            "allergens": d.allergens or [],
                            "price": float(d.price),
                            "prep_minutes": d.prep_minutes,
                            "rating": float(d.rating) if d.rating is not None else None,
                            "eligible_for_user": eligible,
                            "ineligible_reason": reason,
                        }
                    )
                return _ok(
                    {
                        "restaurant": {"id": rest.id, "name": rest.name, "is_open": rest.is_open},
                        "dishes": items,
                        "count": len(items),
                    }
                )
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
        """Add a menu item to the authenticated user's cart."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call("add_to_cart", {"dish_id": dish_id, "quantity": quantity})
                user = _get_user(db)
                cart_data = cart_service.add_item_to_cart(db, user, args["dish_id"], args["quantity"])
                return _ok(cart_data)
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def update_cart_item(item_id: str, quantity: int) -> dict:
        """Update the quantity of a single item in the authenticated user's cart."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call("update_cart_item", {"item_id": item_id, "quantity": quantity})
                user = _get_user(db)
                return _ok(cart_service.update_cart_item(db, user, uuid.UUID(args["item_id"]), args["quantity"]))
            except ValueError:
                return _err(AppError(status_code=400, code="INVALID_ITEM_ID", message="Invalid item_id UUID."))
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def remove_from_cart(item_id: str) -> dict:
        """Remove a single item from the authenticated user's cart without clearing other items."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call("remove_from_cart", {"item_id": item_id})
                user = _get_user(db)
                return _ok(cart_service.remove_cart_item(db, user, uuid.UUID(args["item_id"])))
            except ValueError:
                return _err(AppError(status_code=400, code="INVALID_ITEM_ID", message="Invalid item_id UUID."))
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def view_cart(include_details: bool = True) -> dict:
        """View the authenticated user's current cart."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                validate_tool_call("view_cart", {"include_details": include_details})
                user = _get_user(db)
                cart = cart_service.get_or_create_active_cart(db, user.id)
                return _ok(cart_service.build_cart_response(db, cart))
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def preview_order(delivery_address: str | None = None, high_value_approved: bool = False) -> dict:
        """Validate the cart and generate an order preview with a confirmation ID and delivery address."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call(
                    "preview_order",
                    {"delivery_address": delivery_address, "high_value_approved": high_value_approved},
                )
                user = _get_user(db)
                preview = order_service.preview_order(
                    db,
                    user,
                    high_value_approved=args["high_value_approved"],
                    delivery_address=args.get("delivery_address"),
                )
                return _ok(preview)
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def place_order(
        confirmation_id: str,
        high_value_approved: bool = False,
        delivery_address: str | None = None,
        address_confirmed: bool = False,
    ) -> dict:
        """Place an order using a valid confirmation ID after confirming the preview and delivery address."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call(
                    "place_order",
                    {
                        "confirmation_id": confirmation_id,
                        "high_value_approved": high_value_approved,
                        "delivery_address": delivery_address,
                        "address_confirmed": address_confirmed,
                    },
                )
                user = _get_user(db)
                conf_uuid = uuid.UUID(args["confirmation_id"])
                if args["high_value_approved"]:
                    conf = db.get(OrderConfirmation, conf_uuid)
                    if conf and conf.user_id == user.id and conf.used_at is None:
                        conf.high_value_approved = True
                        db.commit()
                order = order_service.place_order(
                    db,
                    user,
                    conf_uuid,
                    delivery_address=args["delivery_address"],
                    address_confirmed=args.get("address_confirmed", False),
                )
                return _ok(order)
            except ValueError:
                return _err(
                    AppError(status_code=400, code="INVALID_CONFIRMATION_ID", message="Invalid confirmation_id UUID.")
                )
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def track_order(order_id: str | None = None) -> dict:
        """Track a specific order by order_id (full UUID or unique prefix), or omit order_id to list recent orders."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call("track_order", {"order_id": order_id})
                user = _get_user(db)
                raw_id = (args.get("order_id") or "").strip()
                if not raw_id:
                    orders = order_service.list_user_orders(db, user)[:10]
                    return _ok(
                        {
                            "orders": [
                                {
                                    "order_id": str(o.id),
                                    "status": o.status,
                                    "total_amount": float(o.total_amount),
                                    "estimated_delivery_minutes": o.estimated_delivery_minutes,
                                    "created_at": o.created_at.isoformat(),
                                }
                                for o in orders
                            ],
                            "count": len(orders),
                        }
                    )

                order = _resolve_order(db, user, raw_id)
                return _ok(
                    {
                        "order_id": str(order.id),
                        "status": order.status,
                        "total_amount": float(order.total_amount),
                        "estimated_delivery_minutes": order.estimated_delivery_minutes,
                        "status_history": order.status_history or [],
                        "items": [
                            {"dish_id": i.dish_id, "quantity": i.quantity, "unit_price": float(i.unit_price)}
                            for i in order.items
                        ],
                    }
                )
            except ValueError:
                return _err(AppError(status_code=400, code="INVALID_ORDER_ID", message="Invalid order_id UUID."))
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def cancel_order(order_id: str, reason: str | None = None) -> dict:
        """Cancel an eligible order belonging to the authenticated user."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call("cancel_order", {"order_id": order_id, "reason": reason})
                user = _get_user(db)
                resolved = _resolve_order(db, user, args["order_id"])
                order = order_service.cancel_user_order(db, user, resolved.id)
                return _ok({"order_id": str(order.id), "status": order.status, "reason": args["reason"]})
            except ValueError:
                return _err(AppError(status_code=400, code="INVALID_ORDER_ID", message="Invalid order_id UUID."))
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def get_order_timeline(order_id: str, limit: int = 50) -> dict:
        """Return the chronological tracking timeline for an order belonging to the authenticated user."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call("get_order_timeline", {"order_id": order_id, "limit": limit})
                user = _get_user(db)
                order = _resolve_order(db, user, args["order_id"])
                safe_limit = min(max(1, int(args["limit"])), 100)
                events = order_service.build_order_timeline(order, limit=safe_limit)
                return _ok({"order_id": str(order.id), "status": order.status, "events": events})
            except ValueError:
                return _err(AppError(status_code=400, code="INVALID_ORDER_ID", message="Invalid order_id UUID."))
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def clear_cart(confirmed: bool = False) -> dict:
        """Clear all items from the authenticated user's cart. Requires explicit user permission (confirmed=true)."""
        if not confirmed:
            return _err(
                AppError(
                    status_code=403,
                    code="CONFIRMATION_REQUIRED",
                    message="Explicit user permission (confirmed=true) is required to clear the cart.",
                )
            )
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                validate_tool_call("clear_cart", {"confirmed": confirmed})
                user = _get_user(db)
                cart_data = cart_service.clear_cart(db, user)
                return _ok(cart_data)
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def get_weather(location: str | None = None) -> dict:
        """Fetch current weather for a city (defaults to user's saved city) for weather-based food recommendations."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                args = validate_tool_call("get_weather", {"location": location})
                user = _get_user(db)
                target_location = (args.get("location") or user.city or "").strip()
                return _ok(weather_service.get_weather(target_location))
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def get_user_profile() -> dict:
        """View the authenticated user's saved delivery address, allergens, default budget, and diet."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                validate_tool_call("get_user_profile", {})
                user = _get_user(db)
                return _ok(user_service.get_profile_snapshot(user))
            except AppError as exc:
                return _err(exc)

    @traceable(run_type="tool")
    def update_user_profile(
        address: str | None = None,
        allergens: list[str] | None = None,
        default_budget: float | None = None,
        diet: str | None = None,
        city: str | None = None,
    ) -> dict:
        """Update ONLY address, allergens, default_budget, diet (veg/jain/eggetarian/nonveg), or city when explicitly requested by the user."""
        SessionLocal = get_session_factory()
        with SessionLocal() as db:
            try:
                payload = {
                    k: v
                    for k, v in {
                        "address": address,
                        "allergens": allergens,
                        "default_budget": default_budget,
                        "diet": diet,
                        "city": city,
                    }.items()
                    if v is not None
                }
                args = validate_tool_call("update_user_profile", payload)
                user = _get_user(db)
                return _ok(
                    user_service.update_allowed_profile_fields(
                        db,
                        user,
                        address=args.get("address"),
                        allergens=args.get("allergens"),
                        default_budget=args.get("default_budget"),
                        diet=args.get("diet"),
                        city=args.get("city"),
                    )
                )
            except AppError as exc:
                return _err(exc)

    return [
        search_restaurants,
        get_menu,
        add_to_cart,
        update_cart_item,
        remove_from_cart,
        view_cart,
        preview_order,
        place_order,
        track_order,
        cancel_order,
        get_order_timeline,
        clear_cart,
        get_weather,
        get_user_profile,
        update_user_profile,
    ]
