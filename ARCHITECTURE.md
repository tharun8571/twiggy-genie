# Twiggy Genie — Architecture

## High-Level System Architecture

```mermaid
flowchart TB
    User["User (Web / Mobile Browser)"] --> Web["Next.js App (web/)"]
    ExtMCP["External MCP Clients\n(Claude / Cursor / Cline / Evaluator)"] -->|"Streamable HTTP\nBearer Token"| MCP["FastMCP Server\n/mcp (app/mcp/server.py)"]

    Web -->|"REST + SSE\n(Chat / Cart / Orders / Live Tracking)"| API["FastAPI Backend\n(app/main.py)"]
    Web <-->|"WebRTC/WS Ephemeral Token\nAudio In/Out"| Live["Gemini Live\n(gemini-3.8-live)"]
    Web -->|"POST /api/v1/voice/tools/execute"| Voice["Voice Tool Bridge\n(app/voice/tool_bridge.py)"]
    Web -.->|"Lazy-load .webp CDN"| CDN["Cloudinary CDN\n(food-images.json)"]

    API --> Guard["Security Gateways\ninput_gateway · tool_gateway · output_validator"]
    Guard --> ADK["Google ADK Agent\n(genie_agent.py)"]

    ADK -->|"Default: Native (fast)"| Native["In-Process Tools\n(app/agent/adk_tools.py)"]
    ADK -.->|"UI Toggle: MCP"| MCP

    Native --> Services["Shared Commerce Services\n(restaurant, cart, order, dietary, memory, context, weather)"]
    MCP --> Services
    Voice --> Services

    Services --> Redis["Upstash Redis\n(Cache & Rate Limits)"]
    Services --> DB["Supabase PostgreSQL\n(Source of Truth)"]
    API --> LangSmith["LangSmith Observability\n(Optional @traceable + ADK)"]
```

## Database ER Diagram

```mermaid
erDiagram
    restaurants ||--o{ dishes : "has 25"
    users ||--o{ carts : "owns"
    carts ||--o{ cart_items : "contains"
    dishes ||--o{ cart_items : "referenced by"
    users ||--o{ orders : "places"
    carts ||--o{ orders : "converted to"
    orders ||--o{ order_items : "contains"
    dishes ||--o{ order_items : "snapshot of"
    users ||--o{ order_confirmations : "requests"
    carts ||--o{ order_confirmations : "confirms"
    users ||--o{ conversation_threads : "owns"
    conversation_threads ||--o{ conversation_messages : "contains"
    users ||--o{ genie_user_memories : "stores"
```

## Request & Safety Flows

### Order Confirmation Safety (Enforced in Code)
1. User requests checkout → `preview_order` validates open restaurant, dietary/allergen rules, computes SHA-256 `cart_snapshot_hash`, calculates ETA (`prep_minutes + distance travel`), checks `> ₹2,000` high-value threshold, and persists an expiring `OrderConfirmation` row.
2. User explicitly confirms → `place_order(confirmation_id, high_value_approved)` acquires row lock (`SELECT ... FOR UPDATE`), verifies ownership, expiry, single-use, unchanged `cart_snapshot_hash`, live open status, live dietary/allergen safety, and high-value approval before committing the order.

### Guardrail Layers
- **Input Gateway** (`app/guardrails/input_gateway.py`): length check, Unicode normalization, prompt-injection patterns, out-of-scope filter (weather allowed), secret redaction, sliding-window rate limit.
- **Pre-Tool Gateway** (`app/guardrails/tool_gateway.py`): strict `ALLOWED_TOOLS` allowlist, Pydantic argument schemas (quantity bounds, `confirmation_id` length, `clear_cart` requires `confirmed=true`, `location` max length).
- **Authoritative Service Rules** (`app/services/dietary_service.py`, `cart_service.py`, `order_service.py`): hard HTTP 403 on allergen/diet violations with safe alternatives, multi-restaurant cart support (validating open status & diet/allergens across every restaurant), closed-restaurant block, server-side pricing only.
- **Output & Tool Response Guards** (`app/guardrails/output_validator.py`, `genie_agent.py`): recursive nested secret redaction (`_redact_nested`), unsafe HTML stripping, and internal prompt leakage blocking.

### Live Order Tracking (SSE)
- `GET /api/v1/orders/{order_id}/events` streams authoritative status transitions (`order.snapshot`, `order.status_changed`, `order.completed`, `order.cancelled`) from PostgreSQL with `Last-Event-ID` replay and heartbeat support.
- Dev/test lifecycle transitions are driven by `app/services/simulator.py` when `ORDER_SIMULATOR_ENABLED=true`.

## Key Engineering Trade-Offs

| Decision | Trade-Off & Rationale |
|---|---|
| **UI `Native \| MCP` Tool Toggle** | Defaulting web chat to in-process native tools (`adk_tools.py`) eliminates per-turn HTTP `/mcp/` handshake overhead (reducing latency significantly), while keeping a live toggle to route the exact same ADK agent through remote `/mcp` (`McpToolset`) so reviewers can verify full MCP compliance side by side. All 11 tools share the exact same Commerce Services and guardrails. |
| **Pre-Uploaded Cloudinary Map (`food-images.json`)** | Avoids adding a DB migration or calling Cloudinary's API at runtime. Verified `dish_id`, `restaurant_id`, and normalized base dish names map straight to CDN `.webp` URLs with lazy loading and icon fallback. |
| **SSE instead of WebSockets for Tracking** | Order tracking is server-to-client push. FastAPI SSE integrates cleanly with HTTP auth, proxies, and `Last-Event-ID` reconnection without duplicating stateful WebSocket infrastructure (WebSockets are reserved for bidirectional Gemini Live audio). |
| **`InMemorySessionService` in M6 Evals** | Using `InMemorySessionService` inside `evaluate_agent.py` avoids remote `DatabaseSessionService` round-trips for throwaway single-turn eval sessions, while every tool call still reads/writes real Supabase PostgreSQL. Production chat persists threads in PostgreSQL. |
| **Upstash Redis as Optional Cache Layer** | Redis caches read-only restaurant searches and weather (`15 min`) and backs rate limiting when enabled, with automatic graceful fallback so Redis outages never block ordering. Transactional checks (prices, stock, allergens, confirmations) always read PostgreSQL directly. |
| **Dish Query Filter (`dish_query`) + Rule 10** | Added an optional `dish_query` filter to `search_restaurants` and capped blind menu exploration to 2–3 menus. In real M6 evaluation, this raised success from `84%` to **`100%` (`25/25`)**, cut total tokens by **34%**, and cut P95 latency by **40%**. |
| **No SQLite Fallback** | Enforces PostgreSQL-specific types (`JSONB`, `UUID`, `ON CONFLICT`) and row-level locking (`FOR UPDATE`) identically between development and production. |
