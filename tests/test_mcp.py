"""End-to-end tests for the authenticated /mcp Streamable HTTP server using the official MCP client."""

import json
import socket
import threading
import time

import anyio
import httpx
import pytest
import uvicorn
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

import app.mcp_server as mcp_server_module
from app.config import settings
from app.main import app
from app.services.dataset_loader import seed_database


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def live_mcp_server(tmp_path_factory):
    """Run the real FastAPI + /mcp server in a background thread for MCP client testing."""
    db_dir = tmp_path_factory.mktemp("mcp_db")
    db_path = db_dir / "test_mcp.db"

    from app.database import Base, create_db_engine
    from sqlalchemy.orm import sessionmaker

    engine = create_db_engine(f"sqlite:///{db_path}")
    TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    with TestSessionLocal() as db:
        seed_database(db, "data/twiggy_genie_v1")

    # Point app & MCP server to this isolated test DB
    from contextlib import contextmanager
    from app.database import get_db

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def override_get_mcp_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    orig_seed_flag = settings.SEED_ON_STARTUP
    orig_mcp_db = mcp_server_module.get_mcp_db
    settings.SEED_ON_STARTUP = False
    app.dependency_overrides[get_db] = override_get_db
    mcp_server_module.get_mcp_db = override_get_mcp_db

    port = _find_free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            r = httpx.get(f"{base_url}/health", timeout=1.0)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    else:
        raise RuntimeError("Live MCP test server failed to start")

    try:
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)
        app.dependency_overrides.clear()
        mcp_server_module.get_mcp_db = orig_mcp_db
        settings.SEED_ON_STARTUP = orig_seed_flag
        engine.dispose()


def _parse_tool_json(result) -> dict:
    assert not result.is_error, f"Unexpected MCP tool error: {result.content}"
    text = result.content[0].text
    return json.loads(text)


def test_mcp_unauthenticated_rejected(live_mcp_server):
    resp = httpx.post(f"{live_mcp_server}/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert resp.status_code == 401


def test_mcp_full_authenticated_workflow(live_mcp_server):
    # Create two eval users via Stage 1 /api/eval/token
    token_a = httpx.post(
        f"{live_mcp_server}/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"},
        timeout=15.0,
    ).json()["token"]
    token_b = httpx.post(
        f"{live_mcp_server}/api/eval/token",
        json={"diet": "nonveg", "allergens": [], "city": "Mumbai"},
        timeout=15.0,
    ).json()["token"]

    async def run_flow():
        # Connect User A over real Streamable HTTP MCP client
        async with httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token_a}"},
            timeout=15.0,
        ) as http_client_a:
            async with streamable_http_client(
                f"{live_mcp_server}/mcp", http_client=http_client_a
            ) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()

                    # 1. Verify all 8 required tools are exposed
                    tools_resp = await session.list_tools()
                    tool_names = [t.name for t in tools_resp.tools]
                    expected_tools = [
                        "search_restaurants",
                        "get_menu",
                        "add_to_cart",
                        "view_cart",
                        "preview_order",
                        "place_order",
                        "track_order",
                        "cancel_order",
                    ]
                    assert set(tool_names) == set(expected_tools)

                    # 2. Search restaurants
                    search_res = _parse_tool_json(
                        await session.call_tool(
                            "search_restaurants",
                            {"city": "Bengaluru", "veg_only": True, "limit": 5},
                        )
                    )
                    assert search_res["count"] >= 1

                    # 3. Get menu for R001
                    menu_res = _parse_tool_json(
                        await session.call_tool("get_menu", {"restaurant_id": "R001"})
                    )
                    assert menu_res["restaurant"]["id"] == "R001"
                    assert len(menu_res["dishes"]) == 25

                    # 4. Peanut-containing dish (D0010) MUST be rejected by MCP add_to_cart for User A (allergens=['peanut'])
                    peanut_err = await session.call_tool(
                        "add_to_cart", {"dish_id": "D0010", "quantity": 1}
                    )
                    assert peanut_err.is_error
                    assert "peanut" in peanut_err.content[0].text.lower()
                    empty_cart = _parse_tool_json(await session.call_tool("view_cart", {}))
                    assert empty_cart["items"] == []

                    # Add safe dish D0001 to cart & view cart
                    await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    cart_res = _parse_tool_json(await session.call_tool("view_cart", {}))
                    assert len(cart_res["items"]) == 1
                    assert cart_res["items"][0]["dish_id"] == "D0001"

                    # 5. place_order MUST fail without valid confirmation_id
                    bad_order = await session.call_tool(
                        "place_order", {"confirmation_id": "conf_invalid"}
                    )
                    assert bad_order.is_error

                    # 6. preview_order -> place_order -> track_order -> cancel_order
                    prev_res = _parse_tool_json(
                        await session.call_tool("preview_order", {})
                    )
                    conf_id = prev_res["confirmation_id"]
                    assert conf_id.startswith("conf_")

                    placed_res = _parse_tool_json(
                        await session.call_tool(
                            "place_order", {"confirmation_id": conf_id}
                        )
                    )
                    order_id = placed_res["order_id"]
                    assert placed_res["status"] == "PLACED"

                    tracked_res = _parse_tool_json(
                        await session.call_tool("track_order", {"order_id": order_id})
                    )
                    assert tracked_res["status"] == "PLACED"

                    # 7. User B cannot track User A's order over MCP
                    async with httpx.AsyncClient(
                        headers={"Authorization": f"Bearer {token_b}"},
                        timeout=15.0,
                    ) as http_client_b:
                        async with streamable_http_client(
                            f"{live_mcp_server}/mcp", http_client=http_client_b
                        ) as (read_b, write_b):
                            async with ClientSession(read_b, write_b) as session_b:
                                await session_b.initialize()
                                iso_res = await session_b.call_tool(
                                    "track_order", {"order_id": order_id}
                                )
                                assert iso_res.is_error

                    # 8. User A cancels their order
                    cancel_res = _parse_tool_json(
                        await session.call_tool("cancel_order", {"order_id": order_id})
                    )
                    assert cancel_res["status"] == "CANCELLED"

    anyio.run(run_flow)


def test_mcp_high_value_order_cannot_bypass_second_confirmation(live_mcp_server):
    """Verify direct MCP place_order cannot bypass second explicit confirmation for orders > ₹2,000."""
    token = httpx.post(
        f"{live_mcp_server}/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru"},
        timeout=15.0,
    ).json()["token"]

    async def run_flow():
        async with httpx.AsyncClient(
            headers={"Authorization": f"Bearer {token}"},
            timeout=15.0,
        ) as http_client:
            async with streamable_http_client(
                f"{live_mcp_server}/mcp", http_client=http_client
            ) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    assert len(tools.tools) == 8

                    # Add D0001 * 7 = ₹2,401 (> ₹2,000)
                    await session.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 7})
                    prev = _parse_tool_json(await session.call_tool("preview_order", {}))
                    conf_id = prev["confirmation_id"]
                    assert prev["requires_high_value_confirmation"] is True

                    # Direct MCP place_order without high_value_confirmation_id MUST fail
                    bypass = await session.call_tool("place_order", {"confirmation_id": conf_id})
                    assert bypass.is_error
                    assert "second explicit confirmation" in bypass.content[0].text.lower()

                    # Obtain single-use high_value_confirmation_id and place order over MCP
                    hv_resp = httpx.post(
                        f"{live_mcp_server}/api/orders/confirm-high-value",
                        json={"confirmation_id": conf_id},
                        headers={"Authorization": f"Bearer {token}"},
                        timeout=15.0,
                    )
                    assert hv_resp.status_code == 200
                    hv_id = hv_resp.json()["high_value_confirmation_id"]

                    placed = _parse_tool_json(
                        await session.call_tool(
                            "place_order",
                            {
                                "confirmation_id": conf_id,
                                "high_value_confirmation_id": hv_id,
                            },
                        )
                    )
                    assert placed["status"] == "PLACED"
                    assert placed["total_amount"] > 2000.0

                    # Replay with same tokens must fail
                    replay = await session.call_tool(
                        "place_order",
                        {
                            "confirmation_id": conf_id,
                            "high_value_confirmation_id": hv_id,
                        },
                    )
                    assert replay.is_error

    anyio.run(run_flow)
