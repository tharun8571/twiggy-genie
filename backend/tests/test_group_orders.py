import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.core.exceptions import AppError
from app.models.dish import Dish
from app.models.group_order import GroupOrder, GroupOrderItem, GroupOrderParticipant
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services import group_order_service as gos


def _make_user(name: str = "Alice", diet: str = "veg", allergens: list[str] | None = None) -> User:
    return User(
        id=uuid.uuid4(),
        name=name,
        email=f"{name.lower()}-{uuid.uuid4().hex[:6]}@example.com",
        city="Bengaluru",
        diet=diet,
        allergens=allergens or [],
    )


def _make_rest(rest_id: str = "R001", is_open: bool = True) -> Restaurant:
    return Restaurant(
        id=rest_id,
        name="Spice Hub",
        city="Bengaluru",
        cuisine="North Indian",
        rating=Decimal("4.5"),
        price_band=2,
        is_open=is_open,
        latitude=12.97,
        longitude=77.59,
    )


def _make_dish(dish_id: str = "D001", rest_id: str = "R001", price: str = "200.00", veg_type: str = "veg", allergens: list[str] | None = None) -> Dish:
    return Dish(
        id=dish_id,
        restaurant_id=rest_id,
        name=f"Dish {dish_id}",
        veg_type=veg_type,
        jain_friendly=False,
        spice_level=2,
        allergens=allergens or [],
        price=Decimal(price),
        prep_minutes=15,
        rating=Decimal("4.4"),
    )


def test_invite_token_hashed_and_sanitized() -> None:
    raw, h = gos._generate_invite_token()
    assert len(raw) >= 32
    assert h != raw
    assert gos.hash_invite_token(raw) == h
    assert "<script>" not in gos._sanitize_text("Office <script>alert(1)</script> Lunch", 120)


def test_create_group_order_validates_closed_restaurant() -> None:
    db = MagicMock()
    org = _make_user("Organizer")
    db.get.return_value = _make_rest(is_open=False)
    with pytest.raises(AppError) as exc:
        gos.create_group_order(db, org, restaurant_id="R001", group_name="Lunch")
    assert exc.value.code == "RESTAURANT_CLOSED"


def test_create_group_order_stores_hash_not_raw_token() -> None:
    db = MagicMock()
    org = _make_user("Alice")
    rest = _make_rest()
    added: list = []
    db.add.side_effect = lambda obj: added.append(obj)
    db.flush.side_effect = lambda: [setattr(o, "id", uuid.uuid4()) for o in added if getattr(o, "id", None) is None]
    db.refresh.side_effect = lambda o: setattr(o, "created_at", datetime.now(timezone.utc))
    db.get.side_effect = lambda model, pk: rest if model is Restaurant else org
    db.scalars.return_value.all.return_value = []

    res = gos.create_group_order(db, org, restaurant_id="R001", group_name="Team Lunch")
    assert res["invite_token"]
    assert "/group-order/" in res["invite_url"]
    group_row = next(o for o in added if isinstance(o, GroupOrder))
    assert group_row.invite_token_hash != res["invite_token"]
    assert group_row.invite_token_hash == gos.hash_invite_token(res["invite_token"])


def test_invalid_and_expired_invite_rejected() -> None:
    db = MagicMock()
    with pytest.raises(AppError) as exc:
        gos._get_group_by_token(db, "short")
    assert exc.value.code == "INVALID_INVITE_TOKEN"

    raw, h = gos._generate_invite_token()
    expired_group = GroupOrder(
        id=uuid.uuid4(),
        group_name="Old",
        organizer_user_id=uuid.uuid4(),
        restaurant_id="R001",
        invite_token_hash=h,
        status="OPEN",
        version=1,
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
    )
    db.scalar.return_value = expired_group
    loaded = gos._get_group_by_token(db, raw)
    assert loaded.status == "EXPIRED"

    with pytest.raises(AppError) as exc2:
        gos._require_open_group(loaded)
    assert exc2.value.code == "GROUP_EXPIRED"


def test_participant_cannot_modify_another_participants_item() -> None:
    db = MagicMock()
    alice = _make_user("Alice")
    bob = _make_user("Bob")
    gid = uuid.uuid4()
    alice_p = GroupOrderParticipant(id=uuid.uuid4(), group_order_id=gid, user_id=alice.id, display_name="Alice", role="ORGANIZER", status="ACTIVE")
    bob_p = GroupOrderParticipant(id=uuid.uuid4(), group_order_id=gid, user_id=bob.id, display_name="Bob", role="PARTICIPANT", status="ACTIVE")
    group = GroupOrder(id=gid, group_name="Dinner", organizer_user_id=alice.id, restaurant_id="R001", invite_token_hash="h" * 64, status="OPEN", version=1, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    alice_item = GroupOrderItem(id=uuid.uuid4(), group_order_id=gid, participant_id=alice_p.id, dish_id="D001", quantity=1)

    db.get.side_effect = lambda model, pk: group if model is GroupOrder else (alice_item if model is GroupOrderItem else None)
    db.scalar.return_value = bob_p

    with pytest.raises(AppError) as exc:
        gos.update_group_item(db, bob, gid, alice_item.id, quantity=2)
    assert exc.value.code == "FORBIDDEN"

    with pytest.raises(AppError) as exc2:
        gos.remove_group_item(db, bob, gid, alice_item.id)
    assert exc2.value.code == "FORBIDDEN"


def test_non_member_blocked_from_group_idor() -> None:
    db = MagicMock()
    alice = _make_user("Alice")
    stranger = _make_user("Eve")
    group = GroupOrder(id=uuid.uuid4(), group_name="Private", organizer_user_id=alice.id, restaurant_id="R001", invite_token_hash="x" * 64, status="OPEN", version=1, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    db.get.return_value = group
    db.scalar.return_value = None

    with pytest.raises(AppError) as exc:
        gos.get_group_order_details(db, stranger, group.id)
    assert exc.value.code == "NOT_GROUP_PARTICIPANT"


def test_organizer_only_lock_cancel_and_place() -> None:
    db = MagicMock()
    alice = _make_user("Alice")
    bob = _make_user("Bob")
    gid = uuid.uuid4()
    bob_p = GroupOrderParticipant(id=uuid.uuid4(), group_order_id=gid, user_id=bob.id, display_name="Bob", role="PARTICIPANT", status="ACTIVE")
    group = GroupOrder(id=gid, group_name="Lunch", organizer_user_id=alice.id, restaurant_id="R001", invite_token_hash="h" * 64, status="OPEN", version=1, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))

    db.get.return_value = group
    db.scalar.return_value = bob_p

    with pytest.raises(AppError) as exc1:
        gos.lock_group_order(db, bob, gid)
    assert exc1.value.code == "ORGANIZER_ONLY"

    with pytest.raises(AppError) as exc2:
        gos.cancel_group_order(db, bob, gid)
    assert exc2.value.code == "ORGANIZER_ONLY"

    db.scalar.side_effect = [group, bob_p]
    with pytest.raises(AppError) as exc3:
        gos.place_group_order(db, bob, gid, confirmed=True)
    assert exc3.value.code == "ORGANIZER_ONLY"


def test_add_item_enforces_locked_state_and_allergen_guardrail() -> None:
    db = MagicMock()
    alice = _make_user("Alice", diet="veg", allergens=["peanut"])
    gid = uuid.uuid4()
    alice_p = GroupOrderParticipant(id=uuid.uuid4(), group_order_id=gid, user_id=alice.id, display_name="Alice", role="ORGANIZER", status="ACTIVE")
    rest = _make_rest()
    peanut_dish = _make_dish("D99", allergens=["peanut"])

    locked_group = GroupOrder(id=gid, group_name="Lunch", organizer_user_id=alice.id, restaurant_id="R001", invite_token_hash="h" * 64, status="LOCKED", version=2, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    db.get.side_effect = lambda model, pk: locked_group if model is GroupOrder else (rest if model is Restaurant else peanut_dish)
    db.scalar.return_value = alice_p
    with pytest.raises(AppError) as exc1:
        gos.add_group_item(db, alice, gid, dish_id="D99", quantity=1)
    assert exc1.value.code == "GROUP_LOCKED"

    open_group = GroupOrder(id=gid, group_name="Lunch", organizer_user_id=alice.id, restaurant_id="R001", invite_token_hash="h" * 64, status="OPEN", version=2, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    db.get.side_effect = lambda model, pk: open_group if model is GroupOrder else (rest if model is Restaurant else peanut_dish)
    db.scalars.return_value.all.return_value = []
    with pytest.raises(AppError) as exc2:
        gos.add_group_item(db, alice, gid, dish_id="D99", quantity=1)
    assert exc2.value.code == "ALLERGEN_VIOLATION"


def test_place_group_order_requires_confirmation_high_value_and_prevents_duplicate() -> None:
    db = MagicMock()
    alice = _make_user("Alice", diet="veg")
    gid = uuid.uuid4()
    alice_p = GroupOrderParticipant(id=uuid.uuid4(), group_order_id=gid, user_id=alice.id, display_name="Alice", role="ORGANIZER", status="ACTIVE")
    rest = _make_rest()
    expensive_dish = _make_dish("D01", price="1200.00")
    item = GroupOrderItem(id=uuid.uuid4(), group_order_id=gid, participant_id=alice_p.id, dish_id="D01", quantity=2)

    with pytest.raises(AppError) as exc0:
        gos.place_group_order(db, alice, gid, confirmed=False)
    assert exc0.value.code == "CONFIRMATION_REQUIRED"

    placed_group = GroupOrder(id=gid, group_name="Party", organizer_user_id=alice.id, restaurant_id="R001", invite_token_hash="h" * 64, status="PLACED", version=3, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    db.scalar.side_effect = [placed_group, alice_p]
    with pytest.raises(AppError) as exc_dup:
        gos.place_group_order(db, alice, gid, confirmed=True)
    assert exc_dup.value.code == "GROUP_ALREADY_PLACED"

    open_group = GroupOrder(id=gid, group_name="Party", organizer_user_id=alice.id, restaurant_id="R001", invite_token_hash="h" * 64, status="OPEN", version=1, expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    db.scalar.side_effect = [open_group, alice_p]
    db.scalars.return_value.all.return_value = [item]
    db.get.side_effect = lambda model, pk: rest if model is Restaurant else (expensive_dish if model is Dish else (alice_p if model is GroupOrderParticipant else alice))
    with pytest.raises(AppError) as exc_hv:
        gos.place_group_order(db, alice, gid, confirmed=True, high_value_approved=False)
    assert exc_hv.value.code == "HIGH_VALUE_APPROVAL_REQUIRED"
