import uuid
from datetime import datetime
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class GroupOrder(Base):
    __tablename__ = "group_orders"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_name: Mapped[str] = mapped_column(String(120), nullable=False)
    organizer_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    restaurant_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("restaurants.id", ondelete="RESTRICT"), nullable=False
    )
    invite_token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="OPEN")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    placed_order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    participants = relationship(
        "GroupOrderParticipant", back_populates="group_order", cascade="all, delete-orphan"
    )
    items = relationship("GroupOrderItem", back_populates="group_order", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint(
            "status IN ('OPEN', 'LOCKED', 'PLACED', 'CANCELLED', 'EXPIRED')",
            name="ck_group_orders_valid_status",
        ),
        CheckConstraint("version >= 1", name="ck_group_orders_version_positive"),
        Index("ix_group_orders_organizer_user_id", "organizer_user_id"),
        Index("ix_group_orders_restaurant_id", "restaurant_id"),
        Index("ix_group_orders_status", "status"),
    )


class GroupOrderParticipant(Base):
    __tablename__ = "group_order_participants"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("group_orders.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="PARTICIPANT")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    group_order = relationship("GroupOrder", back_populates="participants")
    items = relationship("GroupOrderItem", back_populates="participant", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("group_order_id", "user_id", name="uq_group_participant_user"),
        CheckConstraint("role IN ('ORGANIZER', 'PARTICIPANT')", name="ck_group_participant_role"),
        CheckConstraint("status IN ('ACTIVE', 'LEFT')", name="ck_group_participant_status"),
        Index("ix_group_participants_group_order_id", "group_order_id"),
        Index("ix_group_participants_user_id", "user_id"),
    )


class GroupOrderItem(Base):
    __tablename__ = "group_order_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_order_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("group_orders.id", ondelete="CASCADE"), nullable=False
    )
    participant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("group_order_participants.id", ondelete="CASCADE"), nullable=False
    )
    dish_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("dishes.id", ondelete="RESTRICT"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    special_instructions: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    group_order = relationship("GroupOrder", back_populates="items")
    participant = relationship("GroupOrderParticipant", back_populates="items")

    __table_args__ = (
        CheckConstraint("quantity > 0 AND quantity <= 50", name="ck_group_item_quantity_bounds"),
        Index("ix_group_items_group_order_id", "group_order_id"),
        Index("ix_group_items_participant_id", "participant_id"),
    )
