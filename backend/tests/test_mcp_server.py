import asyncio
from fastapi.testclient import TestClient

from app.main import app
from app.mcp.server import mcp

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "update_cart_item",
    "remove_from_cart",
    "clear_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "get_order_timeline",
    "cancel_order",
    "get_weather",
    "get_user_profile",
    "update_user_profile",
}


def test_exactly_eight_mcp_tools_registered() -> None:
    tools = asyncio.run(mcp.list_tools())
    names = {t.name for t in tools}
    assert names == EXPECTED_TOOLS
    assert len(tools) == 15


def test_mcp_endpoint_requires_bearer_token() -> None:
    with TestClient(app) as client:
        resp = client.post(
            "/mcp/",
            json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        )
        assert resp.status_code == 401
