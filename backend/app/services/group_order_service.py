import hashlib
import hmac
import re
import secrets
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.models.group_order import GroupOrder, GroupOrderItem, GroupOrderParticipant
from app.models.order import Order, OrderItem
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services.delivery_service import estimate_delivery_eta
from app.services.dietary_service import validate_dish_for_user
from app.services.memory_service import save_order_memory

_HTML_TAG_RE = re.compile(r"<[^>]+>")
MAX_GROUP_EXPIRY_MINUTES = 24 * 60
MIN_GROUP_EXPIRY_MINUTES = 10
MAX_PARTICIPANTS_PER_GROUP = 50
MAX_ITEM_QTY = 50


def hash_invite_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _generate_invite_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, hash_invite_token(raw)


def _sanitize_text(value: str | None, max_len: int) -> str:
    if not value:
        return ""
    norm = unicodedata.normalize("NFKC", value)
    norm = _HTML_TAG_RE.sub("", norm)
    norm = "".join(ch for ch in norm if unicodedata.category(ch)[0] != "C")
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm[:max_len]


def _display_name_for_user(user: User) -> str:
    if user.name and user.name.strip():
        return _sanitize_text(user.name, 80) or "Guest"
    if user.email and "@" in user.email:
        return _sanitize_text(user.email.split("@")[0], 80) or "Guest"
    return "Guest"


def _bump_version(group: GroupOrder) -> None:
    group.version = int(group.version or 1) + 1


def _sync_expiry(db: Session, group: GroupOrder, commit: bool = True) -> None:
    now = datetime.now(timezone.utc)
    if group.status in ("OPEN", "LOCKED") and group.expires_at < now:
        group.status = "EXPIRED"
        _bump_version(group)
        if commit:
            db.commit()
            db.refresh(group)


def _get_group_by_token(db: Session, raw_token: str) -> GroupOrder:
    cleaned = (raw_token or "").strip()
    if len(cleaned) < 20 or len(cleaned) > 128:
        raise AppError(status_code=404, code="INVALID_INVITE_TOKEN", message="Invalid or revoked invitation link.")
    digest = hash_invite_token(cleaned)
    group = db.scalar(select(GroupOrder).where(GroupOrder.invite_token_hash == digest))
    if not group or not hmac.compare_digest(group.invite_token_hash, digest):
        raise AppError(status_code=404, code="INVALID_INVITE_TOKEN", message="Invalid or revoked invitation link.")
    _sync_expiry(db, group)
    return group


def _get_active_participant(db: Session, group_id: uuid.UUID, user_id: uuid.UUID) -> GroupOrderParticipant | None:
    return db.scalar(
        select(GroupOrderParticipant).where(
            GroupOrderParticipant.group_order_id == group_id,
            GroupOrderParticipant.user_id == user_id,
            GroupOrderParticipant.status == "ACTIVE",
        )
    )


def _require_participant(db: Session, group: GroupOrder, user: User) -> GroupOrderParticipant:
    participant = _get_active_participant(db, group.id, user.id)
    if not participant:
        raise AppError(status_code=403, code="NOT_GROUP_PARTICIPANT", message="Join this group order first to access it.")
    return participant


def _require_organizer(db: Session, group: GroupOrder, user: User) -> GroupOrderParticipant:
    if group.organizer_user_id != user.id:
        raise AppError(status_code=403, code="ORGANIZER_ONLY", message="Only the group organizer can perform this action.")
    participant = _require_participant(db, group, user)
    if participant.role != "ORGANIZER":
        raise AppError(status_code=403, code="ORGANIZER_ONLY", message="Only the group organizer can perform this action.")
    return participant


def _require_open_group(group: GroupOrder) -> None:
    if group.status == "EXPIRED":
        raise AppError(status_code=409, code="GROUP_EXPIRED", message="This group order has expired.")
    if group.status == "LOCKED":
        raise AppError(status_code=409, code="GROUP_LOCKED", message="This group order is locked by the organizer.")
    if group.status == "CANCELLED":
        raise AppError(status_code=409, code="GROUP_CANCELLED", message="This group order has been cancelled.")
    if group.status == "PLACED":
        raise AppError(status_code=409, code="GROUP_ALREADY_PLACED", message="This group order has already been placed.")


def _build_invite_url(raw_token: str) -> str:
    base = get_settings().FRONTEND_BASE_URL.rstrip("/")
    return f"{base}/group-order/{raw_token}"


def build_group_snapshot(db: Session, group: GroupOrder, viewer_user_id: uuid.UUID) -> dict:
    """Authoritative shared cart snapshot computed from live PostgreSQL dish prices."""
    _sync_expiry(db, group)
    rest = db.get(Restaurant, group.restaurant_id)
    participants = db.scalars(
        select(GroupOrderParticipant)
        .where(GroupOrderParticipant.group_order_id == group.id, GroupOrderParticipant.status == "ACTIVE")
        .order_by(GroupOrderParticipant.joined_at.asc())
    ).all()
    items = db.scalars(
        select(GroupOrderItem)
        .where(GroupOrderItem.group_order_id == group.id)
        .order_by(GroupOrderItem.created_at.asc())
    ).all()

    items_by_participant: dict[uuid.UUID, list[dict]] = {p.id: [] for p in participants}
    grand_total = Decimal("0.00")
    all_items_out: list[dict] = []

    for it in items:
        dish = db.get(Dish, it.dish_id)
        if not dish:
            continue
        unit_price = Decimal(str(dish.price))
        line_total = unit_price * it.quantity
        grand_total += line_total
        row = {
            "id": str(it.id),
            "participant_id": str(it.participant_id),
            "dish_id": dish.id,
            "dish_name": dish.name,
            "veg_type": dish.veg_type,
            "quantity": int(it.quantity),
            "unit_price": float(unit_price),
            "item_total": float(line_total),
            "special_instructions": it.special_instructions,
        }
        items_by_participant.setdefault(it.participant_id, []).append(row)
        all_items_out.append(row)

    participants_out = []
    for p in participants:
        p_items = items_by_participant.get(p.id, [])
        p_subtotal = round(sum(x["item_total"] for x in p_items), 2)
        participants_out.append(
            {
                "id": str(p.id),
                "display_name": p.display_name,
                "role": p.role,
                "is_me": p.user_id == viewer_user_id,
                "subtotal": p_subtotal,
                "items": p_items,
                "joined_at": p.joined_at.isoformat(),
            }
        )

    settings = get_settings()
    return {
        "id": str(group.id),
        "group_name": group.group_name,
        "status": group.status,
        "version": int(group.version or 1),
        "is_organizer": group.organizer_user_id == viewer_user_id,
        "restaurant": {
            "id": rest.id,
            "name": rest.name,
            "city": rest.city,
            "cuisine": rest.cuisine,
            "rating": float(rest.rating) if rest and rest.rating is not None else None,
            "is_open": bool(rest.is_open) if rest else False,
        }
        if rest
        else {"id": group.restaurant_id, "name": group.restaurant_id, "is_open": False},
        "expires_at": group.expires_at.isoformat(),
        "locked_at": group.locked_at.isoformat() if group.locked_at else None,
        "placed_order_id": str(group.placed_order_id) if group.placed_order_id else None,
        "participants": participants_out,
        "participant_count": len(participants_out),
        "items": all_items_out,
        "total_amount": float(grand_total),
        "requires_high_value_approval": float(grand_total) > settings.HIGH_VALUE_ORDER_THRESHOLD,
        "high_value_threshold": float(settings.HIGH_VALUE_ORDER_THRESHOLD),
    }


def list_user_group_orders(db: Session, user: User) -> list[dict]:
    group_ids = list(
        db.scalars(
            select(GroupOrderParticipant.group_order_id)
            .where(GroupOrderParticipant.user_id == user.id, GroupOrderParticipant.status == "ACTIVE")
        ).all()
    )
    if not group_ids:
        return []
    groups = db.scalars(
        select(GroupOrder).where(GroupOrder.id.in_(group_ids)).order_by(GroupOrder.updated_at.desc())
    ).all()
    return [build_group_snapshot(db, g, user.id) for g in groups]


def create_group_order(
    db: Session,
    organizer: User,
    *,
    restaurant_id: str,
    group_name: str,
    expires_in_minutes: int | None = None,
) -> dict:
    clean_name = _sanitize_text(group_name, 120)
    if not clean_name:
        raise AppError(status_code=400, code="INVALID_GROUP_NAME", message="Group name cannot be empty.")

    rest = db.get(Restaurant, restaurant_id)
    if not rest:
        raise AppError(status_code=404, code="RESTAURANT_NOT_FOUND", message=f"Restaurant '{restaurant_id}' not found.")
    if not rest.is_open:
        raise AppError(status_code=400, code="RESTAURANT_CLOSED", message="Cannot start a group order for a closed restaurant.")

    settings = get_settings()
    mins = expires_in_minutes if expires_in_minutes is not None else settings.GROUP_ORDER_DEFAULT_EXPIRE_MINUTES
    mins = min(max(MIN_GROUP_EXPIRY_MINUTES, int(mins)), MAX_GROUP_EXPIRY_MINUTES)

    raw_token, token_hash = _generate_invite_token()
    group = GroupOrder(
        group_name=clean_name,
        organizer_user_id=organizer.id,
        restaurant_id=rest.id,
        invite_token_hash=token_hash,
        status="OPEN",
        version=1,
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=mins),
    )
    db.add(group)
    db.flush()

    db.add(
        GroupOrderParticipant(
            group_order_id=group.id,
            user_id=organizer.id,
            display_name=_display_name_for_user(organizer),
            role="ORGANIZER",
            status="ACTIVE",
        )
    )
    db.commit()
    db.refresh(group)

    snap = build_group_snapshot(db, group, organizer.id)
    snap["invite_token"] = raw_token
    snap["invite_url"] = _build_invite_url(raw_token)
    return snap


def get_invite_preview(db: Session, raw_token: str) -> dict:
    """Safe invite preview that leaks NO participant items, emails, or internal IDs."""
    group = _get_group_by_token(db, raw_token)
    rest = db.get(Restaurant, group.restaurant_id)
    organizer = db.get(User, group.organizer_user_id)
    count = len(
        db.scalars(
            select(GroupOrderParticipant.id).where(
                GroupOrderParticipant.group_order_id == group.id,
                GroupOrderParticipant.status == "ACTIVE",
            )
        ).all()
    )
    return {
        "group_name": group.group_name,
        "status": group.status,
        "expires_at": group.expires_at.isoformat(),
        "organizer_name": _display_name_for_user(organizer) if organizer else "Organizer",
        "participant_count": count,
        "restaurant": {
            "id": rest.id,
            "name": rest.name,
            "city": rest.city,
            "cuisine": rest.cuisine,
            "rating": float(rest.rating) if rest and rest.rating is not None else None,
            "is_open": bool(rest.is_open) if rest else False,
        }
        if rest
        else {"id": group.restaurant_id, "name": group.restaurant_id, "is_open": False},
        "can_join": group.status == "OPEN",
    }


def join_group_order(db: Session, user: User, raw_token: str, display_name: str | None = None) -> dict:
    group = _get_group_by_token(db, raw_token)
    existing = db.scalar(
        select(GroupOrderParticipant).where(
            GroupOrderParticipant.group_order_id == group.id,
            GroupOrderParticipant.user_id == user.id,
        )
    )
    if existing and existing.status == "ACTIVE":
        return build_group_snapshot(db, group, user.id)

    _require_open_group(group)

    active_count = len(
        db.scalars(
            select(GroupOrderParticipant.id).where(
                GroupOrderParticipant.group_order_id == group.id,
                GroupOrderParticipant.status == "ACTIVE",
            )
        ).all()
    )
    if active_count >= MAX_PARTICIPANTS_PER_GROUP:
        raise AppError(status_code=409, code="GROUP_FULL", message="This group order has reached its participant limit.")

    clean_display = _sanitize_text(display_name, 80) or _display_name_for_user(user)
    if existing:
        existing.status = "ACTIVE"
        existing.display_name = clean_display
    else:
        db.add(
            GroupOrderParticipant(
                group_order_id=group.id,
                user_id=user.id,
                display_name=clean_display,
                role="PARTICIPANT",
                status="ACTIVE",
            )
        )
    _bump_version(group)
    db.commit()
    db.refresh(group)
    return build_group_snapshot(db, group, user.id)


def get_group_order_details(db: Session, user: User, group_id: uuid.UUID) -> dict:
    group = db.get(GroupOrder, group_id)
    if not group:
        raise AppError(status_code=404, code="GROUP_NOT_FOUND", message="Group order not found.")
    _require_participant(db, group, user)
    return build_group_snapshot(db, group, user.id)


def add_group_item(
    db: Session,
    user: User,
    group_id: uuid.UUID,
    *,
    dish_id: str,
    quantity: int,
    special_instructions: str | None = None,
) -> dict:
    if quantity <= 0 or quantity > MAX_ITEM_QTY:
        raise AppError(status_code=400, code="INVALID_QUANTITY", message=f"Quantity must be between 1 and {MAX_ITEM_QTY}.")

    group = db.get(GroupOrder, group_id)
    if not group:
        raise AppError(status_code=404, code="GROUP_NOT_FOUND", message="Group order not found.")
    _sync_expiry(db, group)
    participant = _require_participant(db, group, user)
    _require_open_group(group)

    dish = db.get(Dish, dish_id)
    if not dish:
        raise AppError(status_code=404, code="DISH_NOT_FOUND", message=f"Dish '{dish_id}' not found.")
    if dish.restaurant_id != group.restaurant_id:
        raise AppError(
            status_code=400,
            code="WRONG_RESTAURANT",
            message="This dish does not belong to the group order's restaurant.",
        )

    rest = db.get(Restaurant, group.restaurant_id)
    if not rest or not rest.is_open:
        raise AppError(status_code=400, code="RESTAURANT_CLOSED", message="Restaurant is currently closed.")

    validate_dish_for_user(db, dish, user)
    clean_notes = _sanitize_text(special_instructions, 200) or None

    existing = db.scalar(
        select(GroupOrderItem).where(
            GroupOrderItem.group_order_id == group.id,
            GroupOrderItem.participant_id == participant.id,
            GroupOrderItem.dish_id == dish.id,
        )
    )
    if existing:
        new_qty = existing.quantity + quantity
        if new_qty > MAX_ITEM_QTY:
            raise AppError(status_code=400, code="INVALID_QUANTITY", message=f"Maximum quantity per dish is {MAX_ITEM_QTY}.")
        existing.quantity = new_qty
        if clean_notes is not None:
            existing.special_instructions = clean_notes
    else:
        db.add(
            GroupOrderItem(
                group_order_id=group.id,
                participant_id=participant.id,
                dish_id=dish.id,
                quantity=quantity,
                special_instructions=clean_notes,
            )
        )
    _bump_version(group)
    db.commit()
    db.refresh(group)
    return build_group_snapshot(db, group, user.id)


def update_group_item(
    db: Session,
    user: User,
    group_id: uuid.UUID,
    item_id: uuid.UUID,
    *,
    quantity: int,
    special_instructions: str | None = None,
) -> dict:
    if quantity <= 0 or quantity > MAX_ITEM_QTY:
        raise AppError(status_code=400, code="INVALID_QUANTITY", message=f"Quantity must be between 1 and {MAX_ITEM_QTY}.")

    group = db.get(GroupOrder, group_id)
    if not group:
        raise AppError(status_code=404, code="GROUP_NOT_FOUND", message="Group order not found.")
    _sync_expiry(db, group)
    participant = _require_participant(db, group, user)
    _require_open_group(group)

    item = db.get(GroupOrderItem, item_id)
    if not item or item.group_order_id != group.id:
        raise AppError(status_code=404, code="GROUP_ITEM_NOT_FOUND", message="Group order item not found.")
    if item.participant_id != participant.id:
        raise AppError(status_code=403, code="FORBIDDEN", message="You can only modify your own items.")

    dish = db.get(Dish, item.dish_id)
    if not dish:
        raise AppError(status_code=404, code="DISH_NOT_FOUND", message="Dish not found.")
    validate_dish_for_user(db, dish, user)

    item.quantity = quantity
    if special_instructions is not None:
        item.special_instructions = _sanitize_text(special_instructions, 200) or None
    _bump_version(group)
    db.commit()
    db.refresh(group)
    return build_group_snapshot(db, group, user.id)


def remove_group_item(db: Session, user: User, group_id: uuid.UUID, item_id: uuid.UUID) -> dict:
    group = db.get(GroupOrder, group_id)
    if not group:
        raise AppError(status_code=404, code="GROUP_NOT_FOUND", message="Group order not found.")
    _sync_expiry(db, group)
    participant = _require_participant(db, group, user)
    _require_open_group(group)

    item = db.get(GroupOrderItem, item_id)
    if not item or item.group_order_id != group.id:
        raise AppError(status_code=404, code="GROUP_ITEM_NOT_FOUND", message="Group order item not found.")
    if item.participant_id != participant.id:
        raise AppError(status_code=403, code="FORBIDDEN", message="You can only remove your own items.")

    db.delete(item)
    _bump_version(group)
    db.commit()
    db.refresh(group)
    return build_group_snapshot(db, group, user.id)


def leave_group_order(db: Session, user: User, group_id: uuid.UUID) -> dict:
    group = db.get(GroupOrder, group_id)
    if not group:
        raise AppError(status_code=404, code="GROUP_NOT_FOUND", message="Group order not found.")
    _sync_expiry(db, group)
    participant = _require_participant(db, group, user)
    if participant.role == "ORGANIZER":
        raise AppError(status_code=400, code="ORGANIZER_CANNOT_LEAVE", message="Organizer cannot leave. Cancel the group order instead.")
    _require_open_group(group)

    for it in list(participant.items):
        db.delete(it)
    participant.status = "LEFT"
    _bump_version(group)
    db.commit()
    return {"status": "left", "group_id": str(group.id)}


def lock_group_order(db: Session, user: User, group_id: uuid.UUID) -> dict:
    group = db.get(GroupOrder, group_id)
    if not group:
        raise AppError(status_code=404, code="GROUP_NOT_FOUND", message="Group order not found.")
    _sync_expiry(db, group)
    _require_organizer(db, group, user)
    if group.status == "LOCKED":
        return build_group_snapshot(db, group, user.id)
    _require_open_group(group)
    group.status = "LOCKED"
    group.locked_at = datetime.now(timezone.utc)
    _bump_version(group)
    db.commit()
    db.refresh(group)
    return build_group_snapshot(db, group, user.id)


def cancel_group_order(db: Session, user: User, group_id: uuid.UUID) -> dict:
    group = db.get(GroupOrder, group_id)
    if not group:
        raise AppError(status_code=404, code="GROUP_NOT_FOUND", message="Group order not found.")
    _sync_expiry(db, group)
    _require_organizer(db, group, user)
    if group.status == "PLACED":
        raise AppError(status_code=409, code="GROUP_ALREADY_PLACED", message="Cannot cancel a placed group order.")
    if group.status == "CANCELLED":
        return build_group_snapshot(db, group, user.id)
    group.status = "CANCELLED"
    _bump_version(group)
    db.commit()
    db.refresh(group)
    return build_group_snapshot(db, group, user.id)


def regenerate_invite_link(db: Session, user: User, group_id: uuid.UUID) -> dict:
    group = db.get(GroupOrder, group_id)
    if not group:
        raise AppError(status_code=404, code="GROUP_NOT_FOUND", message="Group order not found.")
    _sync_expiry(db, group)
    _require_organizer(db, group, user)
    _require_open_group(group)

    raw_token, token_hash = _generate_invite_token()
    group.invite_token_hash = token_hash
    _bump_version(group)
    db.commit()
    db.refresh(group)
    return {
        "group_id": str(group.id),
        "invite_token": raw_token,
        "invite_url": _build_invite_url(raw_token),
        "expires_at": group.expires_at.isoformat(),
    }


def place_group_order(
    db: Session,
    organizer: User,
    group_id: uuid.UUID,
    *,
    confirmed: bool,
    high_value_approved: bool = False,
    delivery_address: str | None = None,
) -> dict:
    if not confirmed:
        raise AppError(
            status_code=403,
            code="CONFIRMATION_REQUIRED",
            message="Explicit organizer confirmation (confirmed=true) is required to place the group order.",
        )

    # Row lock prevents duplicate concurrent placement
    group = db.scalar(select(GroupOrder).where(GroupOrder.id == group_id).with_for_update())
    if not group:
        raise AppError(status_code=404, code="GROUP_NOT_FOUND", message="Group order not found.")
    _sync_expiry(db, group, commit=False)
    _require_organizer(db, group, organizer)

    if group.status == "PLACED":
        raise AppError(status_code=409, code="GROUP_ALREADY_PLACED", message="Group order has already been placed.")
    if group.status == "CANCELLED":
        raise AppError(status_code=409, code="GROUP_CANCELLED", message="Group order has been cancelled.")
    if group.status == "EXPIRED":
        db.commit()
        raise AppError(status_code=409, code="GROUP_EXPIRED", message="Group order has expired.")

    rest = db.get(Restaurant, group.restaurant_id)
    if not rest or not rest.is_open:
        raise AppError(status_code=400, code="RESTAURANT_CLOSED", message="Restaurant is currently closed.")

    items = db.scalars(
        select(GroupOrderItem).where(GroupOrderItem.group_order_id == group.id)
    ).all()
    if not items:
        raise AppError(status_code=400, code="EMPTY_GROUP_CART", message="Cannot place an empty group order.")

    # Aggregate quantities per dish and revalidate dietary/allergen safety per participant
    dish_totals: dict[str, tuple[Dish, int]] = {}
    subtotal = Decimal("0.00")
    for it in items:
        dish = db.get(Dish, it.dish_id)
        if not dish or dish.restaurant_id != group.restaurant_id:
            raise AppError(status_code=409, code="DISH_UNAVAILABLE", message=f"Dish '{it.dish_id}' is no longer available.")
        participant = db.get(GroupOrderParticipant, it.participant_id)
        p_user = db.get(User, participant.user_id) if participant else organizer
        if p_user:
            validate_dish_for_user(db, dish, p_user)
        unit_price = Decimal(str(dish.price))
        subtotal += unit_price * it.quantity
        prev = dish_totals.get(dish.id)
        dish_totals[dish.id] = (dish, (prev[1] + it.quantity) if prev else it.quantity)

    settings = get_settings()
    if float(subtotal) > settings.HIGH_VALUE_ORDER_THRESHOLD and not high_value_approved:
        raise AppError(
            status_code=409,
            code="HIGH_VALUE_APPROVAL_REQUIRED",
            message=f"Group order exceeds ₹{int(settings.HIGH_VALUE_ORDER_THRESHOLD)}; explicit high_value_approved=true is required.",
        )

    now = datetime.now(timezone.utc)
    if group.status == "OPEN":
        group.status = "LOCKED"
        group.locked_at = now

    eta = estimate_delivery_eta(
        [d.prep_minutes or 15 for d, _ in dish_totals.values()],
        rest.latitude,
        rest.longitude,
    )
    address = _sanitize_text(delivery_address, 500) or organizer.address or organizer.city or "Default Address"

    try:
        cart = Cart(user_id=organizer.id, status="CHECKED_OUT")
        db.add(cart)
        db.flush()
        for dish, qty in dish_totals.values():
            db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=qty, unit_price=dish.price))

        order = Order(
            user_id=organizer.id,
            cart_id=cart.id,
            status="PLACED",
            total_amount=subtotal,
            delivery_address=address,
            estimated_delivery_minutes=eta["estimated_delivery_minutes"],
            status_history=[{"status": "PLACED", "at": now.isoformat(), "group_order_id": str(group.id)}],
        )
        db.add(order)
        db.flush()
        for dish, qty in dish_totals.values():
            db.add(OrderItem(order_id=order.id, dish_id=dish.id, quantity=qty, unit_price=dish.price))

        group.status = "PLACED"
        group.placed_order_id = order.id
        _bump_version(group)
        db.commit()
        db.refresh(order)
        db.refresh(group)
    except Exception:
        db.rollback()
        raise

    try:
        save_order_memory(db, organizer.id, rest.name, [d.name for d, _ in dish_totals.values()])
    except Exception:
        pass

    return {
        "order_id": str(order.id),
        "group_id": str(group.id),
        "status": order.status,
        "restaurant": {"id": rest.id, "name": rest.name, "city": rest.city},
        "total_amount": float(order.total_amount),
        "estimated_delivery_minutes": order.estimated_delivery_minutes,
        "group": build_group_snapshot(db, group, organizer.id),
    }
