"""add group orders tables

Revision ID: e5f1a2b3c4d5
Revises: d4bd76dd0556
Create Date: 2026-12-25 19:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e5f1a2b3c4d5"
down_revision: Union[str, None] = "d4bd76dd0556"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "group_orders",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("group_name", sa.String(length=120), nullable=False),
        sa.Column("organizer_user_id", sa.UUID(), nullable=False),
        sa.Column("restaurant_id", sa.String(length=32), nullable=False),
        sa.Column("invite_token_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("placed_order_id", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('OPEN', 'LOCKED', 'PLACED', 'CANCELLED', 'EXPIRED')",
            name="ck_group_orders_valid_status",
        ),
        sa.CheckConstraint("version >= 1", name="ck_group_orders_version_positive"),
        sa.ForeignKeyConstraint(["organizer_user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["placed_order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invite_token_hash"),
    )
    op.create_index("ix_group_orders_organizer_user_id", "group_orders", ["organizer_user_id"])
    op.create_index("ix_group_orders_restaurant_id", "group_orders", ["restaurant_id"])
    op.create_index("ix_group_orders_status", "group_orders", ["status"])

    op.create_table(
        "group_order_participants",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("group_order_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("display_name", sa.String(length=80), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("role IN ('ORGANIZER', 'PARTICIPANT')", name="ck_group_participant_role"),
        sa.CheckConstraint("status IN ('ACTIVE', 'LEFT')", name="ck_group_participant_status"),
        sa.ForeignKeyConstraint(["group_order_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("group_order_id", "user_id", name="uq_group_participant_user"),
    )
    op.create_index("ix_group_participants_group_order_id", "group_order_participants", ["group_order_id"])
    op.create_index("ix_group_participants_user_id", "group_order_participants", ["user_id"])

    op.create_table(
        "group_order_items",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("group_order_id", sa.UUID(), nullable=False),
        sa.Column("participant_id", sa.UUID(), nullable=False),
        sa.Column("dish_id", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("special_instructions", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("quantity > 0 AND quantity <= 50", name="ck_group_item_quantity_bounds"),
        sa.ForeignKeyConstraint(["group_order_id"], ["group_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["participant_id"], ["group_order_participants.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["dish_id"], ["dishes.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_group_items_group_order_id", "group_order_items", ["group_order_id"])
    op.create_index("ix_group_items_participant_id", "group_order_items", ["participant_id"])


def downgrade() -> None:
    op.drop_index("ix_group_items_participant_id", table_name="group_order_items")
    op.drop_index("ix_group_items_group_order_id", table_name="group_order_items")
    op.drop_table("group_order_items")

    op.drop_index("ix_group_participants_user_id", table_name="group_order_participants")
    op.drop_index("ix_group_participants_group_order_id", table_name="group_order_participants")
    op.drop_table("group_order_participants")

    op.drop_index("ix_group_orders_status", table_name="group_orders")
    op.drop_index("ix_group_orders_restaurant_id", table_name="group_orders")
    op.drop_index("ix_group_orders_organizer_user_id", table_name="group_orders")
    op.drop_table("group_orders")
