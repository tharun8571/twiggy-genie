import uuid
from decimal import Decimal
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.models.order_confirmation import OrderConfirmation
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services.dietary_service import validate_dish_for_user


def get_or_create_active_cart(db: Session, user_id: uuid.UUID) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.user_id == user_id, Cart.status == "ACTIVE"))
    if not cart:
        cart = Cart(user_id=user_id, status="ACTIVE")
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def invalidate_cart_confirmations(db: Session, cart_id: uuid.UUID) -> None:
    """Invalidate any unused order confirmations for this cart when cart contents change."""
    db.execute(
        delete(OrderConfirmation).where(
            OrderConfirmation.cart_id == cart_id,
            OrderConfirmation.used_at.is_(None),
        )
    )


def build_cart_response(db: Session, cart: Cart) -> dict:
    items_out: list[dict] = []
    subtotal = Decimal("0.00")
    restaurants_by_id: dict[str, dict] = {}

    for item in cart.items:
        dish = db.get(Dish, item.dish_id)
        rest = db.get(Restaurant, dish.restaurant_id) if dish else None
        if rest and rest.id not in restaurants_by_id:
            restaurants_by_id[rest.id] = {
                "id": rest.id,
                "name": rest.name,
                "city": rest.city,
                "is_open": rest.is_open,
            }
        unit_price = Decimal(str(item.unit_price))
        item_total = unit_price * item.quantity
        subtotal += item_total
        items_out.append(
            {
                "id": str(item.id),
                "dish_id": item.dish_id,
                "dish_name": dish.name if dish else item.dish_id,
                "restaurant_id": rest.id if rest else (dish.restaurant_id if dish else None),
                "restaurant_name": rest.name if rest else None,
                "quantity": item.quantity,
                "unit_price": float(unit_price),
                "item_total": float(item_total),
            }
        )

    restaurants_list = list(restaurants_by_id.values())
    if len(restaurants_list) == 1:
        restaurant_out = restaurants_list[0]
    elif len(restaurants_list) > 1:
        restaurant_out = {
            "id": None,
            "name": f"{len(restaurants_list)} restaurants",
            "city": restaurants_list[0]["city"],
            "is_open": all(r["is_open"] for r in restaurants_list),
        }
    else:
        restaurant_out = None

    return {
        "cart_id": str(cart.id),
        "restaurant": restaurant_out,
        "restaurants": restaurants_list,
        "items": items_out,
        "subtotal": float(subtotal),
        "total_amount": float(subtotal),
    }


def add_item_to_cart(db: Session, user: User, dish_id: str, quantity: int) -> dict:
    if quantity <= 0:
        raise AppError(status_code=400, code="INVALID_QUANTITY", message="Quantity must be greater than zero.")

    dish = db.get(Dish, dish_id)
    if not dish:
        raise AppError(status_code=404, code="DISH_NOT_FOUND", message=f"Dish '{dish_id}' not found.")

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if not restaurant or not restaurant.is_open:
        raise AppError(status_code=400, code="RESTAURANT_CLOSED", message="Restaurant is currently closed.")

    validate_dish_for_user(db, dish, user)
    cart = get_or_create_active_cart(db, user.id)

    existing = next((i for i in cart.items if i.dish_id == dish_id), None)
    if existing:
        existing.quantity += quantity
        existing.unit_price = dish.price
    else:
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity, unit_price=dish.price))

    invalidate_cart_confirmations(db, cart.id)
    db.commit()
    db.refresh(cart)
    return build_cart_response(db, cart)


def update_cart_item(db: Session, user: User, item_id: uuid.UUID, quantity: int) -> dict:
    if quantity <= 0:
        raise AppError(status_code=400, code="INVALID_QUANTITY", message="Quantity must be greater than zero.")

    item = db.get(CartItem, item_id)
    if not item:
        raise AppError(status_code=404, code="CART_ITEM_NOT_FOUND", message="Cart item not found.")

    cart = db.get(Cart, item.cart_id)
    if not cart or cart.user_id != user.id:
        raise AppError(status_code=403, code="FORBIDDEN", message="Cannot access another user's cart.")

    dish = db.get(Dish, item.dish_id)
    if not dish:
        raise AppError(status_code=404, code="DISH_NOT_FOUND", message="Dish not found.")

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if not restaurant or not restaurant.is_open:
        raise AppError(status_code=400, code="RESTAURANT_CLOSED", message="Restaurant is currently closed.")

    validate_dish_for_user(db, dish, user)
    item.quantity = quantity
    item.unit_price = dish.price
    invalidate_cart_confirmations(db, cart.id)
    db.commit()
    db.refresh(cart)
    return build_cart_response(db, cart)


def remove_cart_item(db: Session, user: User, item_id: uuid.UUID) -> dict:
    item = db.get(CartItem, item_id)
    if not item:
        raise AppError(status_code=404, code="CART_ITEM_NOT_FOUND", message="Cart item not found.")

    cart = db.get(Cart, item.cart_id)
    if not cart or cart.user_id != user.id:
        raise AppError(status_code=403, code="FORBIDDEN", message="Cannot access another user's cart.")

    db.delete(item)
    invalidate_cart_confirmations(db, cart.id)
    db.commit()
    db.refresh(cart)
    return build_cart_response(db, cart)


def clear_cart(db: Session, user: User) -> dict:
    cart = get_or_create_active_cart(db, user.id)
    db.execute(delete(CartItem).where(CartItem.cart_id == cart.id))
    invalidate_cart_confirmations(db, cart.id)
    db.commit()
    db.refresh(cart)
    return build_cart_response(db, cart)
