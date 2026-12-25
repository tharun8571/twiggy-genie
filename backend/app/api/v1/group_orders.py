import asyncio
import json
import uuid
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db, get_session_factory
from app.core.exceptions import AppError
from app.guardrails.input_gateway import check_rate_limit
from app.models.group_order import GroupOrder
from app.models.user import User
from app.services import group_order_service

router = APIRouter(prefix="/api/group-orders", tags=["group-orders"])


class CreateGroupOrderRequest(BaseModel):
    restaurant_id: str = Field(..., min_length=1, max_length=32)
    group_name: str = Field(..., min_length=1, max_length=120)
    expires_in_minutes: int | None = Field(default=None, ge=10, le=1440)


class JoinGroupOrderRequest(BaseModel):
    invite_token: str = Field(..., min_length=20, max_length=128)
    display_name: str | None = Field(default=None, max_length=80)


class AddGroupItemRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=32)
    quantity: int = Field(..., ge=1, le=50)
    special_instructions: str | None = Field(default=None, max_length=200)


class UpdateGroupItemRequest(BaseModel):
    quantity: int = Field(..., ge=1, le=50)
    special_instructions: str | None = Field(default=None, max_length=200)


class PlaceGroupOrderRequest(BaseModel):
    confirmed: bool = False
    high_value_approved: bool = False
    delivery_address: str | None = Field(default=None, max_length=500)


def _check_invite_rate_limit(key: str) -> None:
    if not check_rate_limit(f"group-invite:{key}"):
        raise AppError(status_code=429, code="RATE_LIMITED", message="Too many invitation attempts. Please wait a moment.")


@router.get("")
def list_my_group_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return group_order_service.list_user_group_orders(db, current_user)


@router.post("")
def create_group(
    payload: CreateGroupOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return group_order_service.create_group_order(
        db,
        current_user,
        restaurant_id=payload.restaurant_id,
        group_name=payload.group_name,
        expires_in_minutes=payload.expires_in_minutes,
    )


@router.get("/invite/{invite_token}")
def preview_invite(
    invite_token: str,
    request: Request,
    db: Session = Depends(get_db),
) -> dict:
    client_ip = request.client.host if request.client else "unknown"
    _check_invite_rate_limit(client_ip)
    return group_order_service.get_invite_preview(db, invite_token)


@router.post("/join")
def join_group(
    payload: JoinGroupOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    _check_invite_rate_limit(str(current_user.id))
    return group_order_service.join_group_order(
        db,
        current_user,
        payload.invite_token,
        display_name=payload.display_name,
    )


@router.get("/{group_id}")
def get_group(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return group_order_service.get_group_order_details(db, current_user, group_id)


@router.get("/{group_id}/participants")
def get_participants(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return group_order_service.get_group_order_details(db, current_user, group_id)["participants"]


@router.get("/{group_id}/items")
def get_items(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return group_order_service.get_group_order_details(db, current_user, group_id)["items"]


@router.post("/{group_id}/items")
def add_item(
    group_id: uuid.UUID,
    payload: AddGroupItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return group_order_service.add_group_item(
        db,
        current_user,
        group_id,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        special_instructions=payload.special_instructions,
    )


@router.patch("/{group_id}/items/{item_id}")
def update_item(
    group_id: uuid.UUID,
    item_id: uuid.UUID,
    payload: UpdateGroupItemRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return group_order_service.update_group_item(
        db,
        current_user,
        group_id,
        item_id,
        quantity=payload.quantity,
        special_instructions=payload.special_instructions,
    )


@router.delete("/{group_id}/items/{item_id}")
def delete_item(
    group_id: uuid.UUID,
    item_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return group_order_service.remove_group_item(db, current_user, group_id, item_id)


@router.post("/{group_id}/leave")
def leave_group(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return group_order_service.leave_group_order(db, current_user, group_id)


@router.post("/{group_id}/lock")
def lock_group(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return group_order_service.lock_group_order(db, current_user, group_id)


@router.post("/{group_id}/cancel")
def cancel_group(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return group_order_service.cancel_group_order(db, current_user, group_id)


@router.post("/{group_id}/invite-link/regenerate")
def regenerate_link(
    group_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return group_order_service.regenerate_invite_link(db, current_user, group_id)


@router.post("/{group_id}/place-order")
def place_group(
    group_id: uuid.UUID,
    payload: PlaceGroupOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return group_order_service.place_group_order(
        db,
        current_user,
        group_id,
        confirmed=payload.confirmed,
        high_value_approved=payload.high_value_approved,
        delivery_address=payload.delivery_address,
    )


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@router.get("/{group_id}/events")
async def stream_group_events(
    group_id: uuid.UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """Authenticated SSE stream pushing authoritative group cart snapshots on version change."""
    initial = group_order_service.get_group_order_details(db, current_user, group_id)
    user_id = current_user.id

    async def event_gen() -> AsyncGenerator[str, None]:
        last_version = int(initial["version"])
        yield _sse("group.snapshot", initial)
        ticks = 0
        SessionLocal = get_session_factory()

        while initial["status"] in ("OPEN", "LOCKED"):
            if await request.is_disconnected():
                break
            await asyncio.sleep(2.0)
            ticks += 1

            with SessionLocal() as poll_db:
                fresh = poll_db.get(GroupOrder, group_id)
                if not fresh:
                    break
                # Re-validate membership on every poll so removed/left users stop receiving events
                if not group_order_service._get_active_participant(poll_db, group_id, user_id):
                    break
                group_order_service._sync_expiry(poll_db, fresh)
                if int(fresh.version or 1) != last_version:
                    last_version = int(fresh.version or 1)
                    snap = group_order_service.build_group_snapshot(poll_db, fresh, user_id)
                    yield _sse("group.updated", snap)
                    if snap["status"] in ("PLACED", "CANCELLED", "EXPIRED"):
                        break

            if ticks % 10 == 0:
                yield _sse("heartbeat", {"group_id": str(group_id)})

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )
