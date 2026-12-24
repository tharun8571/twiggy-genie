import asyncio
import json
import uuid
from collections.abc import AsyncGenerator
from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db, get_session_factory
from app.models.order import Order
from app.models.user import User
from app.services.order_service import (
    build_order_timeline,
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


def _format_sse(event: str, data: dict, event_id: str | None = None) -> str:
    lines = []
    if event_id:
        lines.append(f"id: {event_id}")
    lines.append(f"event: {event}")
    lines.append(f"data: {json.dumps(data)}")
    return "\n".join(lines) + "\n\n"


@router.get("/{order_id}/events")
async def stream_order_events(
    order_id: uuid.UUID,
    request: Request,
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Authenticated SSE stream for live order status updates with Last-Event-ID replay."""
    order = get_user_order(db, current_user, order_id)
    timeline = build_order_timeline(order)

    async def event_generator() -> AsyncGenerator[str, None]:
        sent_ids: set[str] = set()
        if last_event_id and last_event_id in {e["event_id"] for e in timeline}:
            for e in timeline:
                sent_ids.add(e["event_id"])
                if e["event_id"] == last_event_id:
                    break
        else:
            yield _format_sse(
                "order.snapshot",
                {
                    "order_id": str(order.id),
                    "status": order.status,
                    "estimated_delivery_minutes": order.estimated_delivery_minutes,
                    "events": timeline,
                },
            )
            for e in timeline:
                sent_ids.add(e["event_id"])

        current_status = order.status
        ticks = 0
        SessionLocal = get_session_factory()

        while current_status not in ("DELIVERED", "CANCELLED"):
            if await request.is_disconnected():
                break
            await asyncio.sleep(2.0)
            ticks += 1

            with SessionLocal() as poll_db:
                fresh = poll_db.get(Order, order_id)
                if not fresh:
                    break
                fresh_events = build_order_timeline(fresh)
                for ev in fresh_events:
                    if ev["event_id"] not in sent_ids:
                        sent_ids.add(ev["event_id"])
                        ev_name = (
                            "order.completed"
                            if ev["new_status"] == "DELIVERED"
                            else "order.cancelled"
                            if ev["new_status"] == "CANCELLED"
                            else "order.status_changed"
                        )
                        yield _format_sse(ev_name, ev, event_id=ev["event_id"])
                current_status = fresh.status

            if ticks % 10 == 0 and current_status not in ("DELIVERED", "CANCELLED"):
                yield _format_sse("heartbeat", {"order_id": str(order_id)})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
