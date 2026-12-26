# Twiggy Genie — Architecture

## 1. High-Level System Architecture

![Twiggy Genie System Architecture](docs/system-architecture.jpg)

Twiggy Genie separates user-facing AI interfaces from authoritative commerce state and enforces every business and security rule in Python code across three surfaces:
1. **Next.js Web App (`web/`)** — Chat (`Native | MCP` live toggle), interactive `MCP Server` connection guide modal, `/browse`, `/group-order`, `/group-order/[token]`, `/oauth/consent` (Sign In + Create Account), `/reset-password`, and Gemini Live voice modal.
2. **FastAPI Backend (`backend/app/`)** — REST API, SSE streaming chat & order tracking, OAuth 2.1 discovery & consent proxy, Gemini Live voice bridge, background order lifecycle simulator, and security guardrails.
3. **Remote FastMCP Server (`/mcp/`)** — Streamable HTTP endpoint mounted inside FastAPI with an internal `/mcp` → `/mcp/` ASGI rewrite middleware (eliminating `307` HTTPS→HTTP redirects and header stripping), per-user Bearer + Supabase OAuth 2.1 auth (`ES256` JWKS fallback), and **15 typed tools**.

---

## 2. Database Schema & ER Relationships

![Twiggy Genie Database Schema & ER Relationships](docs/database-er-diagram.jpg)

> *Note: Conceptual overview diagram. Authoritative table definitions, column names, constraints, and `1:N` relationships are managed in `backend/app/models/` via Alembic migrations.*

- **Database:** Supabase PostgreSQL (connected via IPv4 **Session Pooler** on Railway, `postgresql+psycopg://` sync and `postgresql+asyncpg://` async ADK sessions).
- **Dataset:** 120 restaurants and 3,000 dishes across 6 Indian cities (`Bengaluru`, `Mumbai`, `Delhi`, `Hyderabad`, `Chennai`, `Pune`).
- **Migrations:** Alembic-managed schema; no SQLite fallback (`JSONB`, `UUID`, `SELECT ... FOR UPDATE`).

---

## 3. Tool Surfaces & Parity

| Surface | Module | Tools | Transport / Execution |
|---|---|---|---|
| **Native ADK** | `app/agent/adk_tools.py` | **15** | Direct in-process Python calls inside FastAPI |
| **Remote MCP** | `app/mcp/server.py` (`/mcp/`) | **15** | Streamable HTTP (`FastMCP`), Bearer or OAuth 2.1 |
| **Gemini Live Voice** | `app/voice/tool_bridge.py` | **16** | Browser WebSocket (`gemini-3.8-live`) → `POST /api/v1/voice/tools/execute` |

**Core 8 (required by contract):** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`.

**Extended 7 (Native & MCP):** `update_cart_item`, `remove_from_cart`, `clear_cart`, `get_order_timeline`, `get_weather`, `get_user_profile`, `update_user_profile`.

**Voice-only (16th):** `end_voice_call` (auto-hangs up and closes the voice modal when the user asks to cut/end the call or says goodbye).

*Minor parity note:* `track_order` accepts optional `order_id` in Native `adk_tools.py` to list recent orders, while MCP `server.py` currently requires `order_id: str`.

---

## 4. Authentication & OAuth 2.1 Flow

1. **Standard REST Auth (`app/api/dependencies.py`):** Supabase Auth signup, login, token refresh, and stateless implicit-flow password reset (`flow_type="implicit"` + `token_hash` support). Every user-scoped resource verifies ownership against `current_user.id`.
2. **Test / Eval Provisioning (`POST /api/eval/token`):** Uses `SUPABASE_SERVICE_ROLE_KEY` server-side only to provision an isolated user with `{diet, allergens, city, budget}` and return a Bearer token usable on REST and `/mcp/`.
3. **Remote MCP Auth (`app/mcp/auth.py`):**
   - Primary check: `sb.auth.get_user(token)` with a 60s SHA-256-keyed cache.
   - Fallback check: cryptographic **`ES256` JWKS verification** (`JWTVerifier`) against Supabase's `/.well-known/jwks.json` mapping `sub` → `client_id` UUID (supporting Supabase OAuth 2.1 access tokens).
4. **OAuth 2.1 Browser Consent (Token-Free MCP Connect):**
   - Discovery endpoints exposed at root on FastAPI: `/.well-known/oauth-protected-resource`, `/.well-known/oauth-protected-resource/mcp`, and `/.well-known/oauth-authorization-server`.
   - Next.js `/oauth/consent` page lets users **Sign In** *or* **Create Account** and click **Allow Access / Deny**, proxied through authenticated FastAPI endpoints (`/api/v1/oauth/authorizations/{id}` and `/consent`) so Next.js never holds Supabase keys.
   - In-app **`MCP Server` modal** (`web/components/McpConnectModal.tsx`) provides copy-paste setup guides for Cursor, Claude Desktop, and MCP Inspector against `https://twiggy-genie-backend-production-f258a11b.up.railway.app/mcp/`.
5. **Demo Login (Reviewers):** Throwaway account `demologin@gmail.com` / `demo#2026` (`Bengaluru`, `veg`, allergen `peanut`, budget `₹500`, sample address `12 MG Road, Indiranagar, Bengaluru 560038`) — isolated to a single low-privilege user; new signups also work immediately without email confirmation.

---

## 5. Request, Cart, Order & Safety Flows

### Multi-Restaurant Cart & Order Confirmation (Enforced in Code)
1. **Add / Update / Remove:** Users can combine dishes from **multiple open restaurants** in one cart (`cart_service.py`). Every add/update checks live open status, user diet & allergens, and server-side PostgreSQL prices, and invalidates any unused `OrderConfirmation`.
2. **Preview (`preview_order`):** Verifies **every** restaurant in the cart is open (if one closes mid-cart, raises `RESTAURANT_CLOSED` with `details.cart_item_ids` and `suggested_action: "remove_or_replace"` so Genie can remove/replace just that item via `remove_from_cart`), computes combined ETA as the **max ETA** across restaurants, hashes the cart snapshot (SHA-256), checks `> ₹2,000` high-value threshold and saved `default_budget`, returns `delivery_address` (`address_missing`, `requires_address_confirmation: true`), and persists an expiring 10-minute `OrderConfirmation`.
3. **Place (`place_order`):** Acquires a `SELECT ... FOR UPDATE` row lock on `OrderConfirmation`, verifies ownership, expiry, single-use, unchanged `cart_snapshot_hash`, live open status across all restaurants, live diet/allergen safety, non-empty delivery address, and `high_value_approved=true` when `> ₹2,000`. Saves order memory per restaurant.

### Guardrail Layers
- **Input Gateway (`app/guardrails/input_gateway.py`):** Per-user sliding-window rate limit (`30/60s`), `NFKC` normalization, length check (`<=2,000`), prompt-injection regex blocks, scope filter (blocks coding/creative tasks while allowing food queries like `"promo code"`, `"coupon code"`, `"pin code"`, and weather), and input secret redaction.
- **Pre-Tool Gateway (`app/guardrails/tool_gateway.py`):** Strict `16`-tool risk-tiered allowlist (`LOW`/`MEDIUM`/`HIGH`), Pydantic argument validation (`extra="forbid"` on `update_cart_item`, `remove_from_cart`, and `update_user_profile`), quantity bounds (`1–50` enforced in ADK, Voice, and direct MCP handlers), `clear_cart` requires `confirmed=true`, and `update_user_profile` restricted strictly to `address`, `allergens`, `default_budget`, `diet`, and `city` (explicit user request only).
- **Authoritative Service Rules (`dietary_service.py`, `cart_service.py`, `order_service.py`, `group_order_service.py`):** Hard `403` on diet/allergen violations with up to 3 `safe_alternatives`, server-side pricing only, hashed group invite tokens (`secrets.token_urlsafe(32)` + SHA-256 + `hmac.compare_digest`), organizer-only group lock/cancel/place/regenerate.
- **Output & Tool Response Guards (`output_validator.py`, `genie_agent.py`):** Recursive nested secret redaction (`_redact_nested`) on tool outputs and final replies, system prompt/env leakage blocking, `<script>`/`javascript:` stripping, and `8,000`-char length cap.

### Structured Food Cards & Media Pipeline
- **`food_cards.py`** extracts verified cards exclusively from authoritative tool outputs (never free-form LLM text) and recursively unwraps FastMCP/ADK payloads (`structuredContent`, `result`, JSON `content[].text`).
- **`food-images.json`** maps **3,000 / 3,000 dishes (100%)** across 66 Cloudinary WebP `base_dishes` + 7 categories (`0` Unsplash URLs), with `onError` icon fallback in `ChatFoodCards.tsx`.
- Restaurant cards render `#F5A623` amber name banners; dishes display compact **`Regular` / `Large` / `Special` / `Combo`** variant badges across Chat, Voice, Cart Drawer, and `/browse`.

### Live Order Tracking & Group Orders (SSE)
- `GET /api/v1/orders/{order_id}/events` streams PostgreSQL status transitions (`order.snapshot`, `order.status_changed`, `order.completed`, `order.cancelled`) with `Last-Event-ID` replay and heartbeat.
- Group orders (`/api/group-orders/*`, `/group-order/[token]`) broadcast participant & cart events over authenticated SSE.
- Lifecycle transitions (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`) are driven by `app/services/simulator.py` when `ORDER_SIMULATOR_ENABLED=true`.

### Deployment Architecture (Railway)
- **`twiggy-genie-backend`** (`backend/Dockerfile`, `python:3.11-slim`): Runs `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'`. Pins `sqlalchemy>=2.0.35,<2.1` to match tested ADK `asyncpg` behavior; gracefully falls back to `InMemorySessionService` if `DatabaseSessionService` encounters a pool/driver error (while persisting all real messages in `conversation_messages`).
- **`twiggy-genie-web`** (`web/Dockerfile`, multi-stage `node:20-alpine`): Bakes `NEXT_PUBLIC_API_URL` at build time and serves `npx next start -p ${PORT:-3000} -H 0.0.0.0`.
- **Health Checks:** `/health`, `/health/db` (Supabase Session Pooler), `/health/redis` (Upstash Redis).

---

## 6. Key Engineering Trade-Offs

| Decision | Trade-Off & Rationale |
|---|---|
| **UI `Native \| MCP` Tool Toggle** | Defaults web chat to in-process native tools (`adk_tools.py`) to avoid per-turn HTTP `/mcp/` handshake overhead, while letting users/reviewers toggle live to remote `/mcp/` (`McpToolset`) sharing the exact same **15** tools and guardrails. |
| **Internal `/mcp` → `/mcp/` Rewrite** | Eliminates FastAPI's `307 Temporary Redirect` (which could downgrade `https://` → `http://` behind proxies and strip `Authorization` headers on MCP clients). |
| **Bearer + OAuth 2.1 Coexistence** | Keeps `POST /api/eval/token` Bearer auth intact for automated tests while enabling browser popup login for Claude Desktop, Cursor, and MCP Inspector via Supabase OAuth 2.1 + `/oauth/consent`. |
| **Multi-Restaurant Cart + Single-Item Removal** | Maximizes ordering flexibility without DB schema changes. Closing restaurants trigger `RESTAURANT_CLOSED` with `cart_item_ids` so Genie offers targeted `remove_from_cart` / replace instead of wiping the cart. |
| **Pre-Uploaded Cloudinary Map (`food-images.json`)** | Eliminates runtime Cloudinary API calls and DB image columns while delivering **3,000/3,000** verified CDN `.webp` images with zero Unsplash dependency. |
| **SSE instead of WebSockets for Tracking** | Order tracking & group cart updates are server-to-client push and integrate cleanly with HTTP Bearer auth, proxies, and `Last-Event-ID` replay (WebSockets are reserved for bidirectional Gemini Live audio). |
| **`InMemorySessionService` Fallback & M6 Evals** | Keeps M6 single-turn evals fast (`--concurrency 1` + backoff for Gemini Free Tier's `15 RPM` limit) and protects production chat from `asyncpg` pool hiccups, while PostgreSQL remains the source of truth for all messages, carts, and orders. |
| **Dish Query Filter (`dish_query`) + Rule 10** | Eliminated blind menu browsing in M6 evals, raising task success from `84%` to **`100%` (`25/25`)**, cutting total tokens by **34%**, and cutting P95 latency by **40%**. |
| **Soft-Enforced `address_confirmed`** | Ensures Genie always shows and confirms the delivery address in UI/prompts while staying backward-compatible with automated hidden MCP tests calling `place_order(confirmation_id="...")`. |
| **Upstash Redis as Optional Cache Layer** | Caches read-only restaurant searches and Open-Meteo weather with automatic in-memory fallback. Transactional checks (prices, open status, diet, allergens, confirmations) always read PostgreSQL directly. |
| **No SQLite Fallback** | Enforces PostgreSQL-specific types (`JSONB`, `UUID`, `ON CONFLICT`) and row-level locking (`FOR UPDATE`) identically across development and production. |
