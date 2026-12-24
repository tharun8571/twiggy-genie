import uuid
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from app.guardrails.tool_gateway import evaluate_tool_call
from app.main import app
from app.models.order import Order
from app.services.order_service import build_order_timeline


def test_build_order_timeline_chronological() -> None:
    oid = uuid.uuid4()
    order = Order(
        id=oid,
        user_id=uuid.uuid4(),
        cart_id=uuid.uuid4(),
        status="PREPARING",
        total_amount=343,
        delivery_address="Bengaluru",
        estimated_delivery_minutes=30,
        status_history=[
            {"status": "PLACED", "at": "2026-12-24T04:00:00+00:00"},
            {"status": "ACCEPTED", "at": "2026-12-24T04:01:00+00:00"},
            {"status": "PREPARING", "at": "2026-12-24T04:02:00+00:00"},
        ],
        created_at=datetime.now(timezone.utc),
    )
    events = build_order_timeline(order)
    assert len(events) == 3
    assert events[0]["event_id"] == f"{oid}:0"
    assert events[0]["previous_status"] is None
    assert events[1]["previous_status"] == "PLACED"
    assert events[2]["new_status"] == "PREPARING"


def test_get_order_timeline_in_pre_tool_gateway() -> None:
    decision = evaluate_tool_call("get_order_timeline", {"order_id": str(uuid.uuid4())})
    assert decision.decision == "ALLOW"
    assert decision.risk == "LOW"


def test_sse_order_events_requires_auth() -> None:
    client = TestClient(app)
    resp = client.get(f"/api/v1/orders/{uuid.uuid4()}/events")
    assert resp.status_code == 401
