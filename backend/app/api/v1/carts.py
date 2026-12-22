import uuid
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.services.cart_service import (
    add_item_to_cart,
    build_cart_response,
    clear_cart,
    get_or_create_active_cart,
    remove_cart_item,
    update_cart_item,
)

router = APIRouter(prefix="/cart", tags=["cart"])


class AddCartItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(..., gt=0)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., gt=0)


@router.get("")
def view_cart(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    cart = get_or_create_active_cart(db, current_user.id)
    return build_cart_response(db, cart)


@router.post("/items")
def add_cart_item(
    payload: AddCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return add_item_to_cart(db, current_user, payload.dish_id, payload.quantity)


@router.patch("/items/{item_id}")
def update_item(
    item_id: uuid.UUID,
    payload: UpdateCartItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return update_cart_item(db, current_user, item_id, payload.quantity)


@router.delete("/items/{item_id}")
def delete_item(
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return remove_cart_item(db, current_user, item_id)


@router.delete("")
def empty_cart(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    return clear_cart(db, current_user)
