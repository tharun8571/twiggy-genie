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


def preview_order(db: Session, user: User, high_value_approved: bool = False) -> dict:
    settings = get_settings()
    cart = get_or_create_active_cart(db, user.id)
    snapshot_hash, subtotal, restaurant, pairs = compute_cart_snapshot_hash(cart, db)

    if not restaurant.is_open:
        raise AppError(status_code=400, code="RESTAURANT_CLOSED", message="Restaurant is currently closed.")

    for dish, _qty in pairs:
        validate_dish_for_user(db, dish, user)

    eta = estimate_delivery_eta(
        [d.prep_minutes or 15 for d, _ in pairs],
        restaurant.latitude,
        restaurant.longitude,
    )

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

    return {
        "confirmation_id": str(confirmation.id),
        "expires_at": expires_at.isoformat(),
        "restaurant": {"id": restaurant.id, "name": restaurant.name, "city": restaurant.city},
        "items": [
            {
                "dish_id": d.id,
                "name": d.name,
                "quantity": q,
                "unit_price": float(d.price),
                "item_total": float(Decimal(str(d.price)) * q),
            }
            for d, q in pairs
        ],
        "subtotal": float(subtotal),
        "delivery_estimate": eta,
        "total_amount": float(subtotal),
        "requires_high_value_approval": requires_high_value_approval,
        "high_value_approved": approved,
        "budget_exceeded": budget_exceeded,
        "user_budget": float(user.default_budget) if user.default_budget is not None else None,
        "validation_status": "valid",
    }


def place_order(
    db: Session, user: User, confirmation_id: uuid.UUID, delivery_address: str | None = None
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

    snapshot_hash, subtotal, restaurant, pairs = compute_cart_snapshot_hash(cart, db)
    if snapshot_hash != confirmation.cart_snapshot_hash:
        raise AppError(
            status_code=409,
            code="CART_OR_PRICE_CHANGED",
            message="Cart contents or prices changed after preview. Generate a new preview.",
        )

    if not restaurant.is_open:
        raise AppError(status_code=400, code="RESTAURANT_CLOSED", message="Restaurant is currently closed.")

    for dish, _qty in pairs:
        validate_dish_for_user(db, dish, user)

    settings = get_settings()
    if float(subtotal) > settings.HIGH_VALUE_ORDER_THRESHOLD and not confirmation.high_value_approved:
        raise AppError(
            status_code=409,
            code="HIGH_VALUE_APPROVAL_REQUIRED",
            message=f"Order exceeds ₹{int(settings.HIGH_VALUE_ORDER_THRESHOLD)}; explicit high_value_approved=true is required.",
        )

    eta = estimate_delivery_eta(
        [d.prep_minutes or 15 for d, _ in pairs],
        restaurant.latitude,
        restaurant.longitude,
    )

    address = delivery_address or user.address or user.city or "Default Address"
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
        save_order_memory(db, user.id, restaurant.name, [d.name for d, _ in pairs])
    except Exception:
        pass

    return {
        "order_id": str(order.id),
        "status": order.status,
        "items": [
            {"dish_id": d.id, "name": d.name, "quantity": q, "unit_price": float(d.price)}
            for d, q in pairs
        ],
        "restaurant": {"id": restaurant.id, "name": restaurant.name, "city": restaurant.city},
        "total_amount": float(order.total_amount),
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
