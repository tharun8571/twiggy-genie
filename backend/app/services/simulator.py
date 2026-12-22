import asyncio
from datetime import datetime, timezone
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.models.order import Order

NEXT_STATUS = {
    "PLACED": "ACCEPTED",
    "ACCEPTED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED",
}


def advance_orders_once() -> int:
    """Advance eligible non-terminal orders by one lifecycle step."""
    SessionLocal = get_session_factory()
    updated = 0
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        orders = db.scalars(
            select(Order).where(Order.status.in_(list(NEXT_STATUS.keys())))
        ).all()
        for order in orders:
            next_state = NEXT_STATUS.get(order.status)
            if not next_state:
                continue
            order.status = next_state
            history = list(order.status_history or [])
            history.append({"status": next_state, "at": now.isoformat()})
            order.status_history = history
            updated += 1
        if updated:
            db.commit()
    return updated


async def run_order_simulator(stop_event: asyncio.Event) -> None:
    """Background task that periodically advances order statuses when enabled."""
    settings = get_settings()
    interval = max(5, settings.ORDER_SIMULATOR_INTERVAL_SECONDS)
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            advance_orders_once()
