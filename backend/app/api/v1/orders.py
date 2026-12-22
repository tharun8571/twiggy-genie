import uuid
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.order import Order
from app.models.user import User
from app.services.order_service import (
    cancel_user_order,
    get_user_order,
    list_user_orders,
    place_order,
    preview_order,
)

router = APIRouter(prefix="/orders", tags=["orders"])


class PreviewOrderRequest(BaseModel):
    high_value_approved: bool = False


class PlaceOrderRequest(BaseModel):
    confirmation_id: uuid.UUID
    delivery_address: str | None = None


def _serialize_order(order: Order) -> dict:
    return {
        "order_id": str(order.id),
        "status": order.status,
        "total_amount": float(order.total_amount),
        "delivery_address": order.delivery_address,
        "estimated_delivery_minutes": order.estimated_delivery_minutes,
        "status_history": order.status_history or [],
        "items": [
            {
                "dish_id": item.dish_id,
                "quantity": item.quantity,
                "unit_price": float(item.unit_price),
            }
            for item in order.items
        ],
        "created_at": order.created_at.isoformat(),
    }


@router.post("/preview")
def preview(
    payload: PreviewOrderRequest = PreviewOrderRequest(),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return preview_order(db, current_user, high_value_approved=payload.high_value_approved)


@router.post("/place")
def place(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return place_order(db, current_user, payload.confirmation_id, payload.delivery_address)


@router.get("")
def list_orders(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    return [_serialize_order(o) for o in list_user_orders(db, current_user)]


@router.get("/{order_id}")
def get_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return _serialize_order(get_user_order(db, current_user, order_id))


@router.post("/{order_id}/cancel")
def cancel_order(
    order_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return _serialize_order(cancel_user_order(db, current_user, order_id))
