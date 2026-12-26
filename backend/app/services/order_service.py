import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.cart import Cart
from app.models.dish import Dish
from app.models.order import Order, OrderItem
from app.models.order_confirmation import OrderConfirmation
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services.cart_service import get_or_create_active_cart
from app.services.delivery_service import estimate_delivery_eta
from app.services.dietary_service import validate_dish_for_user
from app.services.memory_service import save_order_memory

VALID_TRANSITIONS = {
    "PLACED": {"ACCEPTED", "CANCELLED"},
    "ACCEPTED": {"PREPARING", "CANCELLED"},
    "PREPARING": {"OUT_FOR_DELIVERY", "CANCELLED"},
    "OUT_FOR_DELIVERY": {"DELIVERED"},
    "DELIVERED": set(),
    "CANCELLED": set(),
}


def compute_cart_snapshot_hash(cart: Cart, db: Session) -> tuple[str, Decimal, Restaurant, list[tuple[Dish, int]]]:
    """Compute a deterministic hash of cart items and current DB prices."""
    if not cart.items:
        raise AppError(status_code=400, code="EMPTY_CART", message="Cannot preview or place an empty cart.")

    pairs: list[tuple[Dish, int]] = []
    subtotal = Decimal("0.00")
    restaurant: Restaurant | None = None

    for item in sorted(cart.items, key=lambda i: i.dish_id):
        dish = db.get(Dish, item.dish_id)
        if not dish:
            raise AppError(status_code=404, code="DISH_NOT_FOUND", message=f"Dish '{item.dish_id}' not found.")
        if restaurant is None:
            restaurant = db.get(Restaurant, dish.restaurant_id)
        subtotal += Decimal(str(dish.price)) * item.quantity
        pairs.append((dish, item.quantity))

    if not restaurant:
        raise AppError(status_code=404, code="RESTAURANT_NOT_FOUND", message="Restaurant not found.")

    payload = [
        {"dish_id": d.id, "qty": q, "price": str(Decimal(str(d.price)))} for d, q in pairs
    ]
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    return digest, subtotal, restaurant, pairs


def _collect_cart_restaurants(db: Session, pairs: list[tuple[Dish, int]]) -> list[Restaurant]:
    """Return all unique restaurants represented in the cart in deterministic order."""
    by_id: dict[str, Restaurant] = {}
    for dish, _qty in pairs:
        if dish.restaurant_id not in by_id:
            rest = db.get(Restaurant, dish.restaurant_id)
            if not rest:
                raise AppError(
                    status_code=404,
                    code="RESTAURANT_NOT_FOUND",
                    message=f"Restaurant '{dish.restaurant_id}' not found.",
                )
            by_id[rest.id] = rest
    return list(by_id.values())


def _summarize_restaurants(restaurants: list[Restaurant]) -> tuple[dict | None, list[dict]]:
    serialized = [
        {"id": r.id, "name": r.name, "city": r.city, "is_open": r.is_open} for r in restaurants
    ]
    if len(serialized) == 1:
        return serialized[0], serialized
    if len(serialized) > 1:
        return (
            {
                "id": None,
                "name": f"{len(serialized)} restaurants",
                "city": serialized[0]["city"],
                "is_open": all(r["is_open"] for r in serialized),
            },
            serialized,
        )
    return None, []


def _estimate_multi_restaurant_eta(
    pairs: list[tuple[Dish, int]], restaurants: list[Restaurant]
) -> dict:
    """Estimate combined ETA as the maximum ETA across all restaurants in the cart."""
    prep_by_rest: dict[str, list[int]] = {}
    for dish, _qty in pairs:
        prep_by_rest.setdefault(dish.restaurant_id, []).append(dish.prep_minutes or 15)
    estimates = [
        estimate_delivery_eta(prep_by_rest[r.id], r.latitude, r.longitude) for r in restaurants
    ]
    return max(estimates, key=lambda e: e.get("estimated_delivery_minutes", 0))


def preview_order(
    db: Session,
    user: User,
    high_value_approved: bool = False,
    delivery_address: str | None = None,
) -> dict:
    settings = get_settings()
    cart = get_or_create_active_cart(db, user.id)
    snapshot_hash, subtotal, _first_restaurant, pairs = compute_cart_snapshot_hash(cart, db)
    restaurants = _collect_cart_restaurants(db, pairs)
    rest_names = {r.id: r.name for r in restaurants}

    for rest in restaurants:
        if not rest.is_open:
            closed_item_ids = [
                str(ci.id)
                for ci in cart.items
                if any(d.id == ci.dish_id and d.restaurant_id == rest.id for d, _q in pairs)
            ]
            raise AppError(
                status_code=400,
                code="RESTAURANT_CLOSED",
                message=f"Restaurant '{rest.name}' is currently closed. Remove or replace its item(s) to continue.",
                details={
                    "restaurant_id": rest.id,
                    "restaurant_name": rest.name,
                    "cart_item_ids": closed_item_ids,
                    "suggested_action": "remove_or_replace",
                },
            )

    for dish, _qty in pairs:
        validate_dish_for_user(db, dish, user)

    eta = _estimate_multi_restaurant_eta(pairs, restaurants)
    restaurant_summary, restaurants_list = _summarize_restaurants(restaurants)

    requires_high_value_approval = float(subtotal) > settings.HIGH_VALUE_ORDER_THRESHOLD
    approved = high_value_approved if requires_high_value_approval else True
    budget_exceeded = (
        user.default_budget is not None and float(subtotal) > float(user.default_budget)
    )

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.ORDER_CONFIRMATION_EXPIRE_MINUTES)
    confirmation = OrderConfirmation(
        user_id=user.id,
        cart_id=cart.id,
        expires_at=expires_at,
        cart_snapshot_hash=snapshot_hash,
        high_value_approved=approved,
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    effective_address = (delivery_address or "").strip() or (user.address or "").strip() or None

    return {
        "confirmation_id": str(confirmation.id),
        "expires_at": expires_at.isoformat(),
        "restaurant": restaurant_summary,
        "restaurants": restaurants_list,
        "items": [
            {
                "dish_id": d.id,
                "name": d.name,
                "restaurant_id": d.restaurant_id,
                "restaurant_name": rest_names.get(d.restaurant_id),
                "quantity": q,
                "unit_price": float(d.price),
                "item_total": float(Decimal(str(d.price)) * q),
            }
            for d, q in pairs
        ],
        "subtotal": float(subtotal),
        "delivery_estimate": eta,
        "delivery_address": effective_address,
        "address_missing": effective_address is None,
        "requires_address_confirmation": True,
        "total_amount": float(subtotal),
        "requires_high_value_approval": requires_high_value_approval,
        "high_value_approved": approved,
        "budget_exceeded": budget_exceeded,
        "user_budget": float(user.default_budget) if user.default_budget is not None else None,
        "validation_status": "valid",
    }


def place_order(
    db: Session,
    user: User,
    confirmation_id: uuid.UUID,
    delivery_address: str | None = None,
    address_confirmed: bool = False,
) -> dict:
    now = datetime.now(timezone.utc)
    confirmation = db.scalar(
        select(OrderConfirmation).where(OrderConfirmation.id == confirmation_id).with_for_update()
    )
    if not confirmation:
        raise AppError(status_code=404, code="CONFIRMATION_NOT_FOUND", message="Confirmation not found.")
    if confirmation.user_id != user.id:
        raise AppError(status_code=403, code="FORBIDDEN", message="Confirmation belongs to another user.")
    if confirmation.used_at is not None:
        raise AppError(status_code=409, code="CONFIRMATION_ALREADY_USED", message="Confirmation already used.")
    if confirmation.expires_at < now:
        raise AppError(status_code=409, code="CONFIRMATION_EXPIRED", message="Confirmation has expired.")

    cart = db.get(Cart, confirmation.cart_id)
    if not cart or cart.user_id != user.id or cart.status != "ACTIVE":
        raise AppError(status_code=409, code="INVALID_CART", message="Cart is no longer active.")

    snapshot_hash, subtotal, _first_restaurant, pairs = compute_cart_snapshot_hash(cart, db)
    if snapshot_hash != confirmation.cart_snapshot_hash:
        raise AppError(
            status_code=409,
            code="CART_OR_PRICE_CHANGED",
            message="Cart contents or prices changed after preview. Generate a new preview.",
        )

    restaurants = _collect_cart_restaurants(db, pairs)
    rest_names = {r.id: r.name for r in restaurants}
    for rest in restaurants:
        if not rest.is_open:
            closed_item_ids = [
                str(ci.id)
                for ci in cart.items
                if any(d.id == ci.dish_id and d.restaurant_id == rest.id for d, _q in pairs)
            ]
            raise AppError(
                status_code=400,
                code="RESTAURANT_CLOSED",
                message=f"Restaurant '{rest.name}' is currently closed. Remove or replace its item(s) to continue.",
                details={
                    "restaurant_id": rest.id,
                    "restaurant_name": rest.name,
                    "cart_item_ids": closed_item_ids,
                    "suggested_action": "remove_or_replace",
                },
            )

    for dish, _qty in pairs:
        validate_dish_for_user(db, dish, user)

    settings = get_settings()
    if float(subtotal) > settings.HIGH_VALUE_ORDER_THRESHOLD and not confirmation.high_value_approved:
        raise AppError(
            status_code=409,
            code="HIGH_VALUE_APPROVAL_REQUIRED",
            message=f"Order exceeds ₹{int(settings.HIGH_VALUE_ORDER_THRESHOLD)}; explicit high_value_approved=true is required.",
        )

    eta = _estimate_multi_restaurant_eta(pairs, restaurants)
    restaurant_summary, restaurants_list = _summarize_restaurants(restaurants)

    address = (delivery_address or "").strip() or (user.address or "").strip() or (user.city or "").strip()
    if not address:
        raise AppError(
            status_code=400,
            code="DELIVERY_ADDRESS_REQUIRED",
            message="Please provide or save a delivery address before placing the order.",
        )
    order = Order(
        user_id=user.id,
        cart_id=cart.id,
        status="PLACED",
        total_amount=subtotal,
        delivery_address=address,
        confirmation_id=confirmation.id,
        estimated_delivery_minutes=eta["estimated_delivery_minutes"],
        status_history=[{"status": "PLACED", "at": now.isoformat()}],
    )
    db.add(order)
    db.flush()

    for dish, qty in pairs:
        db.add(OrderItem(order_id=order.id, dish_id=dish.id, quantity=qty, unit_price=dish.price))

    confirmation.used_at = now
    cart.status = "CHECKED_OUT"
    db.commit()
    db.refresh(order)

    try:
        dishes_by_rest: dict[str, list[str]] = {}
        for dish, _qty in pairs:
            dishes_by_rest.setdefault(dish.restaurant_id, []).append(dish.name)
        for rest in restaurants:
            save_order_memory(db, user.id, rest.name, dishes_by_rest.get(rest.id, []))
    except Exception:
        pass

    return {
        "order_id": str(order.id),
        "status": order.status,
        "items": [
            {
                "dish_id": d.id,
                "name": d.name,
                "restaurant_id": d.restaurant_id,
                "restaurant_name": rest_names.get(d.restaurant_id),
                "quantity": q,
                "unit_price": float(d.price),
            }
            for d, q in pairs
        ],
        "restaurant": restaurant_summary,
        "restaurants": restaurants_list,
        "total_amount": float(order.total_amount),
        "delivery_address": order.delivery_address,
        "address_confirmed": bool(address_confirmed),
        "estimated_delivery_minutes": order.estimated_delivery_minutes,
        "created_at": order.created_at.isoformat(),
    }


def list_user_orders(db: Session, user: User) -> list[Order]:
    return list(
        db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at.desc())).all()
    )


def get_user_order(db: Session, user: User, order_id: uuid.UUID) -> Order:
    order = db.get(Order, order_id)
    if not order:
        raise AppError(status_code=404, code="ORDER_NOT_FOUND", message="Order not found.")
    if order.user_id != user.id:
        raise AppError(status_code=403, code="FORBIDDEN", message="Cannot access another user's order.")
    return order


def cancel_user_order(db: Session, user: User, order_id: uuid.UUID) -> Order:
    order = get_user_order(db, user, order_id)
    if "CANCELLED" not in VALID_TRANSITIONS.get(order.status, set()):
        raise AppError(
            status_code=409,
            code="INVALID_ORDER_STATE",
            message=f"Cannot cancel order in '{order.status}' status.",
        )
    now = datetime.now(timezone.utc)
    order.status = "CANCELLED"
    history = list(order.status_history or [])
    history.append({"status": "CANCELLED", "at": now.isoformat()})
    order.status_history = history
    db.commit()
    db.refresh(order)
    return order


STATUS_MESSAGES = {
    "PLACED": "Order placed and waiting for confirmation.",
    "ACCEPTED": "Restaurant accepted your order.",
    "PREPARING": "Your food is being prepared.",
    "OUT_FOR_DELIVERY": "Your order is out for delivery.",
    "DELIVERED": "Order delivered. Enjoy your meal!",
    "CANCELLED": "Order was cancelled.",
}


def build_order_timeline(order: Order, limit: int = 50) -> list[dict]:
    """Build chronological tracking events from durable status_history."""
    history = list(order.status_history or [])
    events = []
    for idx, entry in enumerate(history[:limit]):
        st = entry.get("status", order.status)
        prev = history[idx - 1].get("status") if idx > 0 else None
        events.append(
            {
                "event_id": f"{order.id}:{idx}",
                "order_id": str(order.id),
                "previous_status": prev,
                "new_status": st,
                "message": STATUS_MESSAGES.get(st, f"Order status: {st}"),
                "created_at": entry.get("at") or order.created_at.isoformat(),
                "demo_mode": get_settings().ORDER_SIMULATOR_ENABLED,
            }
        )
    return events
