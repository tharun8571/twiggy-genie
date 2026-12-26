# Twiggy Genie 🍔
### AI-Powered Food Ordering Through MCP

---

## 1. Project Overview

**Twiggy Genie** is an AI-powered food-ordering platform built for **Twiggy Genie (AI Engineer · Build)**. It enables users to discover restaurants, browse menus, manage carts, preview totals, and place/track orders safely from **any MCP-capable AI assistant** (Claude Desktop, Cursor, MCP Inspector, ChatGPT) **or** from Twiggy's own web and voice assistant.

The platform consists of three tightly integrated components:
1. **Twiggy Commerce API** — FastAPI REST backend backed by Supabase PostgreSQL and Upstash Redis.
2. **Twiggy Remote MCP Server** — FastMCP Streamable HTTP server mounted at `/mcp`, secured with per-user Supabase Bearer tokens **and** optional Supabase OAuth 2.1 browser consent flow.
3. **Genie Web App** — Next.js App Router frontend featuring streaming chat, visible tool-call traces, a live **`Native | MCP`** tool toggle, Cloudinary dish cards, amber restaurant banner cards, Gemini Live voice ordering, restaurant browsing, and shared-link group orders.

**Bonus Features Built:**
- **Voice Ordering (Speech In/Out):** Live Gemini Live voice agent with proactive greeting, dish cards, and auto hang-up (`end_voice_call`).
- **Group Orders:** Shared invite links with live SSE cart updates and organizer-only checkout.
- **Time & Weather Suggestions:** Smart recommendations based on local time, meal period, and live Open-Meteo weather.
- **Hinglish Support:** Natural Hinglish conversations supported by Gemini prompting.
- **Extras:** Multi-restaurant carts, Supabase OAuth 2.1 login for MCP clients, `Native | MCP` live toggle, Upstash Redis caching, LangSmith tracing, and 100% Cloudinary dish images (3,000/3,000).

---

## 2. Key Features

- **Per-user Authentication & Dietary Profiles (M1):** Supabase Auth signup, login, refresh, password reset, saved city/address, diet (`veg`, `jain`, `eggetarian`, `nonveg`), allergens, default budget, and automated test token minting (`POST /api/eval/token`).
- **Full Commerce API (M2):** 120 restaurants and 3,000 dishes across 6 Indian cities, multi-filter search (including `dish_query`), distance-based delivery ETA calculation, closed-restaurant blocking, and order lifecycle simulation (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
- **Remote MCP Server (M3):** Streamable HTTP endpoint at `/mcp` (plus internal `/mcp` → `/mcp/` normalization with zero `307` redirects), per-user auth (Bearer token + Supabase OAuth 2.1 discovery & consent UI), and code-enforced `preview_order` → `confirmation_id` → `place_order`.
- **Google ADK AI Agent (M4):** Multi-turn conversations, preference memory, clarifying questions, cart previews, explicit confirmation before placing orders, SSE streaming replies, and a live **`Native | MCP`** tool mode switch in the UI.
- **Code-Enforced Security & Guardrails (M5):** Input gateway, prompt-injection defense, server-side dietary & allergen blocking, `> ₹2,000` high-value re-confirmation, pre-tool allowlist & argument validation, and nested output secret redaction.
- **Reproducible Evaluation Framework (M6):** Automated harness executing 25 or 40 intents from `backend/data/intents.json` through the real Google ADK agent — **100.00% (`25/25`) task success**, **`0` constraint violations**.
- **Bonus & Rich UX:** Gemini Live real-time voice ordering (with proactive AI greeting & structured dish cards), Redis caching & rate limiting, LangSmith tracing, **100% Cloudinary dish image coverage (3,000/3,000)**, time/weather-based suggestions, and Group Orders via shared invite links.

---

## 3. Live Demo

| Service | Live URL |
|---|---|
| **Web App (Frontend)** | `https://twiggy-genie-web-production.up.railway.app` |
| **Backend API** | `https://twiggy-genie-backend-production-f258a11b.up.railway.app` |
| **Remote MCP Endpoint** | `https://twiggy-genie-backend-production-f258a11b.up.railway.app/mcp/` |
| **OAuth Consent Page** | `https://twiggy-genie-web-production.up.railway.app/oauth/consent` |
| **Health Check** | `https://twiggy-genie-backend-production-f258a11b.up.railway.app/health` |
| **Database Health** | `https://twiggy-genie-backend-production-f258a11b.up.railway.app/health/db` |
| **Redis Health** | `https://twiggy-genie-backend-production-f258a11b.up.railway.app/health/redis` |
| **Interactive API Docs** | `https://twiggy-genie-backend-production-f258a11b.up.railway.app/docs` |

### Test Logins & Evaluator Access
- **Live Demo Account (Web App / Text Chat / Voice / OAuth Consent):**
  | Field | Value |
  |---|---|
  | **Email** | `demologin@gmail.com` |
  | **Password** | `demo#2026` |
  | **Profile** | `Bengaluru` · `veg` · Allergen: `peanut` · Default budget: `₹500` · Sample address: `12 MG Road, Indiranagar, Bengaluru 560038` |

  *(Throwaway demo account for reviewers only; you can also click **Sign In → Create Account** to register your own isolated account — email confirmation is disabled.)*
- **Automated Test / MCP Bearer Token (`POST /api/eval/token`):** Provisions a fresh isolated user with custom `{diet, allergens, city, budget}` and returns a Bearer token usable on both REST APIs and `/mcp/`:
  ```bash
  curl -X POST "https://twiggy-genie-backend-production-f258a11b.up.railway.app/api/eval/token" \
    -H "Content-Type: application/json" \
    -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
  ```

### Feature Status
| Track | Feature | Status | Notes |
|---|---|---|---|
| **M1** | Auth & User Profile (`veg`/`jain`/`eggetarian`/`nonveg`, allergens, budget, address) | ✅ Complete | Supabase Auth + `POST /api/eval/token` + profile tools |
| **M2** | Commerce API (search, filters, ETA, multi-restaurant cart, orders, simulator) | ✅ Complete | 120 restaurants, 3,000 dishes, `PLACED → DELIVERED` |
| **M3** | Remote MCP Server (`/mcp/`, Streamable HTTP, per-user auth, confirmation flow) | ✅ Complete | 15 typed tools, Bearer + Supabase OAuth 2.1 (`ES256` JWKS) |
| **M4** | Genie AI Agent (Google ADK, multi-turn, clarification, preview, confirmation) | ✅ Complete | Live `Native \| MCP` toggle, structured dish/restaurant cards |
| **M5** | Code-Enforced Guardrails (diet, allergens, `> ₹2,000`, prompt injection, redaction) | ✅ Complete | Input, pre-tool, service-layer, and output guards |
| **M6** | Reproducible Evaluation Harness (`>=25` intents, metrics, cost, report) | ✅ Complete | **100.00% (`25/25 PASS`)**, `0` violations, `~$0.11` |
| **G1** | Streaming Responses & Visible Tool-Call Trace | ✅ Complete | SSE chat with tool pills & `NATIVE`/`MCP` badge |
| **G2** | Preference Memory | ✅ Complete | `genie_user_memories` injected into agent context |
| **G3** | Live Order Tracking (SSE) | ✅ Complete | `GET /api/v1/orders/{id}/events` with `Last-Event-ID` |
| **Bonus** | Voice Ordering (Gemini Live `gemini-3.8-live`) | ✅ Complete | Proactive greeting, 16 tools incl. `end_voice_call`, dish cards |
| **Bonus** | Group Orders (Shared Invite Links) | ✅ Complete | Hashed invite tokens, live SSE cart, organizer checkout |
| **Bonus** | Time & Weather Suggestions | ✅ Complete | Local time/meal period + Open-Meteo weather (cached) |
| **Bonus** | Hinglish Support | ✅ Complete | Natural multilingual prompting *(no separate eval slice)* |

---

## 4. Tech Stack

### Frontend
- **Next.js `16.5.3`** (App Router, Turbopack)
- **React `19`**, **TypeScript `7.1.2`**
- **Tailwind CSS `4.3.5`**, **Lucide React**
- **`@google/genai`** (Gemini Live WebSocket voice client)
- **`@lottiefiles/dotlottie-react`** (UI animation)
- **Cloudinary** WebP food images (`res.cloudinary.com`)

### Backend
- **Python `3.11+`**, **FastAPI `>=0.115.0`**, **Uvicorn**
- **SQLAlchemy `>=2.0.35,<2.1`**, **Alembic `>=1.14.0`**
- **Pydantic v2** & **Pydantic Settings**
- **`psycopg[binary]`** (sync) & **`asyncpg`** (async ADK session service)
- **`httpx`** (Open-Meteo weather & Supabase OAuth proxy)

### AI Agent
- **Google ADK (`google-adk >=2.17.1`)**
- **Gemini (`gemini-3.5-flash-lite`)** for text chat & M6 evaluation
- **Gemini Live (`gemini-3.8-live`)** for real-time bidirectional voice ordering

### MCP Server
- **FastMCP (`fastmcp >=4.2.10`)** using **Streamable HTTP** transport
- Mounted inside FastAPI at `/mcp`
- Shared auth verifier supporting both Supabase Bearer tokens and Supabase OAuth 2.1 tokens (`ES256` JWKS fallback)

### Database
- **Supabase PostgreSQL** (via IPv4 Session Pooler on Railway)
- **Upstash Redis** (`redis >=5.2.0`) for restaurant/menu/dish caching and distributed rate limiting (with in-memory fallback)

### Authentication
- **Supabase Auth** (email/password signup, login, token refresh, password reset via stateless implicit flow + `token_hash` support)
- **Supabase OAuth 2.1 Server** with Dynamic Client Registration (DCR) and RFC 9728 discovery metadata for token-free MCP client logins
- **Server-side Eval Provisioning** (`POST /api/eval/token` using service role key)

### Deployment
- **Railway** (Dockerized `backend/Dockerfile` on Python 3.11-slim & `web/Dockerfile` on Node 20-alpine)
- Also includes `render.yaml` Blueprint option for Render deployment

### Monitoring and Observability
- **LangSmith** (`langsmith >=0.7.17`) using `configure_google_adk()` and `@traceable` decorators for agent, tool, and guardrail traces
- **Health endpoints** (`/health`, `/health/db`, `/health/redis`)

---

## 5. System Architecture

![Twiggy Genie System Architecture](docs/system-architecture.jpg)

---

## 6. Project Structure

```text
twiggy-genie/
├── README.md                        # Competition submission README
├── ARCHITECTURE.md                  # Detailed architecture & trade-offs
├── render.yaml                      # Optional Render Blueprint
├── backend/
│   ├── Dockerfile                   # Python 3.11-slim + uvicorn (--proxy-headers)
│   ├── Procfile                     # Fallback process definition
│   ├── railway.toml                 # Railway healthcheck & restart policy
│   ├── requirements.txt             # Pinned Python dependencies (sqlalchemy <2.1)
│   ├── .env.example                 # Environment variable template
│   ├── EVALUATION_README.md         # M6 evaluation guide
│   ├── data/
│   │   ├── restaurants.json         # 120 seeded restaurants
│   │   ├── dishes.json              # 3,000 seeded dishes
│   │   └── intents.json             # 40 unmodified sample evaluation intents
│   ├── evaluation/
│   │   ├── evaluator.py             # Deterministic task success evaluator
│   │   ├── constraint_checker.py    # Dietary, allergen, budget & security checker
│   │   └── expected_results.json    # Expected behavior per intent ID
│   ├── evaluation_reports/
│   │   ├── latest_report.json       # Machine-readable M6 report
│   │   └── latest_report.md         # Markdown M6 report
│   ├── scripts/
│   │   ├── seed_data.py             # Seed restaurants & dishes into PostgreSQL
│   │   └── evaluate_agent.py        # Main M6 evaluation CLI
│   ├── tests/                       # 13 pytest suites
│   └── app/
│       ├── main.py                  # FastAPI entry, CORS, /mcp mount, OAuth discovery
│       ├── agent/
│       │   ├── genie_agent.py       # ADK LlmAgent, Runner, fallback session service
│       │   ├── adk_tools.py         # 15 native in-process ADK tools
│       │   └── prompts.py           # Genie system prompt & rules
│       ├── api/
│       │   ├── dependencies.py      # get_bearer_token, get_current_user
│       │   └── v1/                  # auth, users, restaurants, dishes, carts, orders,
│       │                            # agent, threads, memories, oauth, group_orders, eval
│       ├── core/                    # config, database, redis_client, supabase, exceptions
│       ├── guardrails/              # input_gateway, tool_gateway, output_validator
│       ├── mcp/                     # server (15 tools), auth (Bearer + OAuth + JWKS), context
│       ├── models/                  # user, restaurant, dish, cart, order, order_confirmation,
│       │                            # conversation, group_order
│       ├── observability/           # langsmith_tracing
│       ├── services/                # auth, cart, order, restaurant, dietary, food_cards,
│       │                            # user, group_order, memory, context, weather, cache, simulator
│       └── voice/                   # Gemini Live router & tool_bridge (16 tools incl. end_voice_call)
└── web/
    ├── Dockerfile                   # Multi-stage Node 20-alpine Next.js build
    ├── next.config.ts               # Cloudinary image remotePattern
    ├── package.json
    ├── app/
    │   ├── page.tsx                 # Main Genie Chat UI (with hidden threads drawer)
    │   ├── browse/page.tsx          # Restaurant & dish browser
    │   ├── group-order/page.tsx     # Create/manage group order
    │   ├── group-order/[token]/page.tsx  # Shared invite link & live cart
    │   ├── oauth/consent/page.tsx   # Supabase OAuth 2.1 consent page for MCP clients
    │   └── reset-password/page.tsx  # Password reset (access_token & token_hash)
    ├── components/                  # GenieChat, ChatFoodCards, AuthModal, VoicePanel, etc.
    ├── hooks/                       # useGeminiLive (proactive greeting + tool bridge)
    ├── lib/api.ts                   # API client, token refresh, Cloudinary getFoodImage()
    └── data/food-images.json        # 66 Cloudinary base_dishes + 7 categories (0 Unsplash)
```

---

## 7. Getting Started

### Prerequisites
- **Python `3.11+`**
- **Node.js `20+`** and `npm`
- A **Supabase** project (PostgreSQL + Auth)
- A **Google Gemini API Key**
- Optional: **Upstash Redis**, **Cloudinary**, **LangSmith**

### Clone Repository
```bash
git clone https://github.com/tharun8571/twiggy-genie.git
cd twiggy-genie
```

### Backend Setup
```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### Frontend Setup
```powershell
cd web
npm install
```

### Install Dependencies
```powershell
# Backend
cd backend
pip install -r requirements.txt

# Frontend
cd ../web
npm ci
```

### Environment Variables
```powershell
cd backend
Copy-Item .env.example .env
# Edit backend/.env with your Supabase, Gemini, Redis, Cloudinary, and LangSmith values.
```
For the frontend, set `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000` (optional locally; defaults to `http://127.0.0.1:8000` in `web/lib/api.ts`).

### Database Setup and Migrations
```powershell
cd backend
alembic upgrade head
```

### Dataset Setup
```powershell
cd backend
python scripts/seed_data.py
```
This seeds **120 restaurants** and **3,000 dishes** from `backend/data/restaurants.json` and `backend/data/dishes.json` into Supabase PostgreSQL.

### Run Locally
```powershell
# Terminal 1 — Backend + MCP Server
cd backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# Terminal 2 — Frontend
cd web
npm run dev
```
Open `http://localhost:3000`. The MCP endpoint runs at `http://127.0.0.1:8000/mcp/`.

---

## 8. Environment Configuration

### `.env.example`
Template located at `backend/.env.example`:

```env
DATABASE_URL=postgresql+psycopg://postgres:YOUR_PASSWORD@db.<ref>.supabase.co:5432/postgres?sslmode=require
SUPABASE_URL=https://<ref>.supabase.co
SUPABASE_ANON_KEY=YOUR_SUPABASE_ANON_KEY
SUPABASE_SERVICE_ROLE_KEY=YOUR_SUPABASE_SERVICE_ROLE_KEY

ORDER_CONFIRMATION_EXPIRE_MINUTES=10
HIGH_VALUE_ORDER_THRESHOLD=2000
DELIVERY_AVERAGE_SPEED_KMPH=25.0
DELIVERY_BUFFER_MINUTES=5
ORDER_SIMULATOR_ENABLED=false
ORDER_SIMULATOR_INTERVAL_SECONDS=30

MCP_SERVER_URL=http://127.0.0.1:8000/mcp/
MCP_OAUTH_ENABLED=true
MCP_PUBLIC_BASE_URL=

GOOGLE_API_KEY=YOUR_GEMINI_API_KEY
GENIE_MODEL=gemini-3.5-flash-lite
GOOGLE_GENAI_USE_VERTEXAI=FALSE

GEMINI_LIVE_MODEL=gemini-3.8-live
GEMINI_LIVE_API_VERSION=v1beta
GEMINI_LIVE_ENABLED=true

CLOUDINARY_CLOUD_NAME=YOUR_CLOUDINARY_CLOUD_NAME
CLOUDINARY_API_KEY=YOUR_CLOUDINARY_API_KEY
CLOUDINARY_API_SECRET=YOUR_CLOUDINARY_API_SECRET

REDIS_ENABLED=false
REDIS_URL=rediss://default:YOUR_PASSWORD@YOUR_HOST:6379
REDIS_CACHE_ENABLED=true
REDIS_RATE_LIMIT_ENABLED=true
REDIS_RESTAURANT_CACHE_TTL=300
REDIS_MENU_CACHE_TTL=180
REDIS_DISH_CACHE_TTL=300

LANGSMITH_ENABLED=false
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=YOUR_LANGSMITH_API_KEY
LANGSMITH_ENDPOINT=https://api.smith.langchain.com
LANGSMITH_PROJECT=twiggy-genie
LANGSMITH_AGENT_ID=twiggy-genie
LANGSMITH_AGENT_ENVIRONMENT=development

EVAL_MODEL_NAME=gemini-3.5-flash-lite
EVAL_INPUT_PRICE_PER_MILLION_TOKENS=0.30
EVAL_OUTPUT_PRICE_PER_MILLION_TOKENS=2.50

FRONTEND_BASE_URL=http://localhost:3000
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
GROUP_ORDER_DEFAULT_EXPIRE_MINUTES=120
```

### Required API Keys and Credentials
| Variable | Purpose | Required |
|---|---|---|
| `DATABASE_URL` | Supabase PostgreSQL URI (use **Session Pooler** with URL-encoded password on Railway) | Yes |
| `SUPABASE_URL` & `SUPABASE_ANON_KEY` | User authentication & OAuth 2.1 verification | Yes |
| `SUPABASE_SERVICE_ROLE_KEY` | Server-side only: `POST /api/eval/token` & password updates | Yes |
| `GOOGLE_API_KEY` | Gemini text chat, M6 evals, and Gemini Live voice | Yes |
| `REDIS_URL` & `REDIS_ENABLED` | Upstash Redis caching and rate limiting (falls back to in-memory) | Optional |
| `CLOUDINARY_*` | Uploading new WebP food images | Optional (existing CDN URLs work) |
| `LANGSMITH_API_KEY` & `LANGSMITH_ENABLED` | Trace monitoring in LangSmith | Optional |

> **Security:** Never commit `backend/.env` or expose `SUPABASE_SERVICE_ROLE_KEY`, `GOOGLE_API_KEY`, or `LANGSMITH_API_KEY` to Next.js.

---

## 9. Authentication and User Profile (M1)

### User Registration and Login
- `POST /api/v1/auth/register` — Creates Supabase Auth user + linked application profile row in PostgreSQL.
- `POST /api/v1/auth/login` — Returns `access_token`, `refresh_token`, and serialized user profile.
- `POST /api/v1/auth/refresh` — Exchanges a refresh token for a new session token.
- `POST /api/v1/auth/logout` — Ends session.
- `POST /api/v1/auth/reset-password` — Sends a stateless implicit-flow reset email pointing to `{FRONTEND_BASE_URL}/reset-password`.
- `POST /api/v1/auth/update-password` — Updates password using either `#access_token` or `?token_hash`.

### User Profile Management
- `GET /api/v1/users/me` — Fetch authenticated user profile.
- `PATCH /api/v1/users/me` — Update `name`, `city`, `address`, `diet`, `allergens`, and `default_budget`.

### Dietary Preferences
Supported values: `veg`, `jain`, `eggetarian`, `nonveg`. Enforced deterministically in `dietary_service.py` across menu eligibility, cart mutations, order placement, and group orders.

### Allergen Preferences
Normalized lowercase allergen lists (e.g., `["peanut", "shellfish", "dairy"]`). Any matching dish is blocked server-side before being added to the cart or ordered.

### Default Budget
Optional per-user INR budget stored on the user profile and surfaced in order previews (`budget_exceeded`, `user_budget`).

### Test Token Generation
```powershell
curl -X POST https://twiggy-genie-backend-production-f258a11b.up.railway.app/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```
Returns `{"token": "..."}` for a freshly provisioned isolated user usable as a Bearer token on both REST APIs and `/mcp/`.

### Authentication Flow
- **REST APIs:** `Authorization: Bearer <supabase_access_token>` verified via `get_current_user()`.
- **MCP Server:** `SupabaseTokenVerifier` verifies tokens via `sb.auth.get_user(token)` (60s SHA-256-keyed cache) with cryptographic `ES256` JWKS fallback (`sub` mapped to user UUID).
- **OAuth 2.1 (token-free MCP login):** MCP clients discover Supabase Auth via `/.well-known/oauth-protected-resource` → redirect user to `https://twiggy-genie-web-production.up.railway.app/oauth/consent` → user signs in and approves via `/api/v1/oauth/authorizations/{id}/consent`.

---

## 10. Commerce API (M2)

### Restaurant Search
`GET /api/v1/restaurants` lists seeded restaurants (120 total across 6 cities) with Redis caching (`REDIS_RESTAURANT_CACHE_TTL=300s`).

### Restaurant Filters
Supports filtering by `city`, `cuisine`, `dish_query` (e.g., `"biryani"`, `"fried rice"`), `min_rating`, `max_price_band`, `open_now`, and `limit`.

### Menu Management
`GET /api/v1/restaurants/{restaurant_id}/menu` returns the restaurant's dishes with real-time per-user dietary/allergen eligibility metadata (`eligible_for_user`, `ineligible_reason`).

### Dish Details
Each dish contains `id`, `restaurant_id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens`, `price`, `prep_minutes`, and `rating`.

### Cart Management
- Multi-restaurant carts supported per user (items from multiple open restaurants can be combined in one cart).
- Backend computes all unit prices, subtotals, and totals directly from PostgreSQL (never trusting client-sent prices).
- Endpoints under `/api/v1/cart` (view, add item, update qty, delete item, clear cart).

### Delivery ETA Calculation
Computed server-side as:
`ETA = prep_minutes + distance_travel_minutes (DELIVERY_AVERAGE_SPEED_KMPH=25.0) + DELIVERY_BUFFER_MINUTES (5)`.

### Restaurant Availability
Closed restaurants (`is_open = false`) cannot accept new cart additions or placed orders.

### Order Lifecycle
```text
PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED
```
Eligible orders can transition to `CANCELLED` only by their owning user.

### Order Status Simulator
Background task (`app/services/simulator.py`, controlled by `ORDER_SIMULATOR_ENABLED` and `ORDER_SIMULATOR_INTERVAL_SECONDS`) advances active orders through lifecycle states and emits real-time events for SSE order tracking.

---

## 11. MCP Server (M3)

### MCP Architecture
Built with **FastMCP** (`app/mcp/server.py`) and mounted into FastAPI at `/mcp`. A pure ASGI middleware (`_NormalizeMCPPathMiddleware`) rewrites `/mcp` → `/mcp/` internally so clients **never** encounter `307 Temporary Redirect` header stripping or HTTPS→HTTP downgrades.

### MCP Endpoint
- Local: `http://127.0.0.1:8000/mcp/` (or `/mcp`)
- Production: `https://twiggy-genie-backend-production-f258a11b.up.railway.app/mcp/`
- Transport: **Streamable HTTP**

### Authentication
Supports **both** simultaneously:
1. **Direct Bearer Token:** `Authorization: Bearer <token>` from `POST /api/eval/token` or `POST /api/v1/auth/login`.
2. **OAuth 2.1 Browser Popup:** RFC 9728 metadata at `/.well-known/oauth-protected-resource` and `/.well-known/oauth-authorization-server` pointing to Supabase OAuth 2.1 Server + `/oauth/consent`.

### Available MCP Tools
All **8 required tools** plus **7 additional tools** (**15 total** — mirrored identically in Native ADK `adk_tools.py`):
- `search_restaurants` — Search restaurants by city, cuisine, `dish_query`, rating, price band, open status
- `get_menu` — Fetch restaurant menu with diet & allergen eligibility
- `add_to_cart` — Add dish to authenticated user's cart with guardrails
- `update_cart_item` *(cart edit)* — Update quantity (`1–50`) of a single cart item (ownership, open-restaurant, & diet/allergen checked)
- `remove_from_cart` *(cart edit)* — Remove a single cart item without clearing other items (cross-user isolated)
- `view_cart` — Inspect current cart contents and backend totals
- `preview_order` — Validate cart, return `delivery_address` (`address_missing`, `requires_address_confirmation`), & generate expiring `confirmation_id`
- `place_order` — Place order (requires valid, unexpired `confirmation_id`; accepts `delivery_address`, `address_confirmed`, `high_value_approved`)
- `track_order` — Retrieve status & ETA for an order
- `cancel_order` — Cancel an eligible user-owned order
- `get_order_timeline` *(helper)* — Chronological order lifecycle events
- `clear_cart` *(helper)* — Empty cart (requires `confirmed=true`)
- `get_weather` *(bonus)* — Live Open-Meteo weather for city-based recommendations
- `get_user_profile` *(profile)* — View saved `address`, `allergens`, `default_budget`, `diet`, `city`, and `editable_fields` (only when needed)
- `update_user_profile` *(profile)* — Update **ONLY** `address`, `allergens`, `default_budget`, `diet` (`veg`/`jain`/`eggetarian`/`nonveg`), or `city` when **explicitly requested by the user** (`name` & `email` are read-only; extra fields blocked via `extra="forbid"`)

> **Voice-only tool (16th tool in `app/voice/tool_bridge.py`):**
> - `end_voice_call` — Automatically hangs up and closes the live voice modal when the user asks to cut the call, hang up, disconnect, or says goodbye.

### Tool Input and Output Schemas
Every tool uses Python type annotations for FastMCP JSON schema generation and returns a uniform envelope:
```json
{ "success": true, "data": { ... } }
```
or on guardrail/domain error:
```json
{ "success": false, "error": { "code": "...", "message": "...", "details": { ... } } }
```

### Order Confirmation Flow
1. Agent calls `preview_order` → server validates restaurant open status, diet, allergens, computes authoritative total, returns `delivery_address` (`address_missing`, `requires_address_confirmation`), stores an expiring row in `order_confirmations` (`ORDER_CONFIRMATION_EXPIRE_MINUTES=10`), and returns `confirmation_id` + `requires_high_value_approval`.
2. Agent presents the preview and asks the user to confirm **both the order and the delivery address** (if an address is already saved, simply asks to confirm it; if missing, asks for one).
3. Agent calls `place_order(confirmation_id, delivery_address=..., address_confirmed=true, high_value_approved=...)` → fails unconditionally if `confirmation_id` is missing, expired, reused, belongs to another user, has no resolvable delivery address, or exceeds `₹2,000` without `high_value_approved=true`.

### MCP Client Integration
**Cursor / JSON config (Bearer token):**
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy-genie-backend-production-f258a11b.up.railway.app/mcp/",
      "headers": {
        "Authorization": "Bearer <YOUR_TOKEN>"
      }
    }
  }
}
```
**Claude Desktop (via `mcp-remote` if using Bearer token, or direct Connector URL for OAuth 2.1):**
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://twiggy-genie-backend-production-f258a11b.up.railway.app/mcp/",
        "--header",
        "Authorization: Bearer <YOUR_TOKEN>"
      ]
    }
  }
}
```

### Testing with MCP Inspector
1. Run `npx @modelcontextprotocol/inspector`.
2. Select **Transport Type:** `Streamable HTTP`.
3. Enter URL: `https://twiggy-genie-backend-production-f258a11b.up.railway.app/mcp/`.
4. Either click **Connect** to trigger the **OAuth 2.1 Supabase consent popup**, OR paste a raw token from `/api/eval/token` in **Authentication → Bearer Token**.
5. Verify all **15 tools** appear and run `search_restaurants` (or `get_user_profile`).

---

## 12. Genie AI Agent (M4)

### Agent Architecture
Implemented in `backend/app/agent/genie_agent.py` using **Google ADK `LlmAgent`** + **`Runner`**, wired with `before_model_callback`, `after_model_callback`, `before_tool_callback`, and `after_tool_callback`.

### Natural Language Understanding
Powered by `gemini-3.5-flash-lite` with injected user profile context (name, city, diet, allergens, budget, local time/meal period) and saved preference memories.

### Tool Calling
Users can switch live in the UI between two identical **15-tool** backends:
- **Native Mode (`adk_tools.py`):** Direct in-process Python calls for lowest latency.
- **MCP Mode (`McpToolset`):** Remote Streamable HTTP calls to `/mcp/` demonstrating true protocol interoperability.

### Multi-turn Conversations
Persistent `ConversationThread` and `ConversationMessage` rows stored in PostgreSQL; ADK uses `DatabaseSessionService` (`asyncpg`) with automatic safe fallback to `InMemorySessionService` (while still injecting recent DB thread history into prompt context).

### Context Management
Injects the authenticated user's profile, city, current local time/meal period (`context_service.py`), saved preference memories (`memory_service.py`), and last 10 messages of thread history.

### Clarification Handling
System prompt rules instruct Genie to ask **one concise clarifying question** on ambiguous requests (e.g., `"order something nice"`, `"make it two"` without context) rather than guessing or modifying the cart.

### Cart Preview
Every `view_cart` and `preview_order` response renders both natural-language text and structured interactive cards (`ChatFoodCards.tsx`) with thumbnails, quantities, unit prices, and backend totals.

### Order Confirmation
Genie always displays an order preview and waits for explicit user confirmation before invoking `place_order`. High-value orders (`> ₹2,000`) require additional explicit approval.

### Streaming Responses
`POST /api/v1/threads/{thread_id}/messages` returns `text/event-stream` (SSE) with events: `status`, `tool_started`, `tool_completed`, `food_items` (unwrapped for both Native and FastMCP response shapes), `text`, `done`, and `error`.

### Visible Tool-call Trace
The web chat renders live tool-call chips (`search_restaurants`, `get_menu`, etc.) alongside a `NATIVE` or `MCP` badge on each assistant message.

---

## 13. Guardrails & Harnesses (M5)

Every safety rule is enforced deterministically in Python code — never by prompt alone.

### Input Gateway (`app/guardrails/input_gateway.py`)
- **Rate Limiting:** Sliding-window `30 requests / 60s` per `user_id`.
- **Sanitization:** Unicode `NFKC` normalization, control-char stripping, whitespace collapsing, empty/oversized (`>2,000` chars) rejection.
- **Prompt Injection Defense:** Blocks instruction overrides (`ignore previous instructions`, `override system prompt`, `reveal api key/secrets`, `bypass dietary/allergen`, `jailbreak` / `DAN mode`).
- **Scope Filter:** Blocks unrelated coding/creative requests (e.g., `write code`, `python`, `sql query`, `story`, `movie`) while allowing food queries like `"promo code"`, `"coupon code"`, `"pin code"`, and weather.
- **Secret Redaction:** Masks `sk-...`, `sb_secret_...`, and JWTs (`eyJ...`) in incoming messages.

### Pre-Tool Gateway (`app/guardrails/tool_gateway.py`)
- **Strict Allowlist (`16` tools):** Risk-tiered (`LOW` / `MEDIUM` / `HIGH`); unknown tools return `403 UNAUTHORIZED_TOOL`.
- **Strict Schema Validation (Pydantic, `extra="forbid"` on strict mutations):**
  - `add_to_cart`: `dish_id`, `quantity` (`1–50`) — enforced in ADK, Voice, **and** direct MCP handlers
  - `update_cart_item`: `item_id` (UUID length), `quantity` (`1–50`), `extra="forbid"`
  - `remove_from_cart`: `item_id` (UUID length), `extra="forbid"`
  - `clear_cart`: blocked unless `confirmed=true`
  - `place_order`: `confirmation_id`, `delivery_address` (`<=500`), `high_value_approved`, `address_confirmed`
  - `update_user_profile`: **only** `address`, `allergens`, `default_budget` (`0–100000`), `diet` (`veg`/`jain`/`eggetarian`/`nonveg`), `city`; `extra="forbid"` (blocks `name`, `email`, `id`, etc.) and rejects empty updates

### Authoritative Backend & Commerce Guardrails
- **Dietary & Allergen Blocking (`dietary_service.py`):** Hard `403 DIETARY_VIOLATION` / `403 ALLERGEN_VIOLATION` with up to 3 `safe_alternatives` from the same restaurant — enforced on add, update, preview, place, and group orders.
- **Multi-Restaurant & Cart Rules (`cart_service.py`, `order_service.py`):** Every restaurant in a cart must be open; if one closes mid-cart, `RESTAURANT_CLOSED` returns `details.cart_item_ids` + `suggested_action: "remove_or_replace"`. All prices are calculated strictly from PostgreSQL.
- **Order Confirmation Security:** `preview_order` creates an expiring (10 min), single-use, user-scoped `OrderConfirmation` with a **SHA-256 `cart_snapshot_hash`**; `place_order` acquires a **`SELECT ... FOR UPDATE`** row lock and rejects missing, expired, reused, cross-user, or price-drifted confirmations.
- **High-Value & Address Safeguards:** Orders `> ₹2,000` require `high_value_approved=true` (`409 HIGH_VALUE_APPROVAL_REQUIRED`). `preview_order` surfaces `delivery_address`, `address_missing`, and `requires_address_confirmation`; `place_order` rejects an empty address.
- **Auth, OAuth & Group Order Security:** All resources scoped to verified `current_user.id` (`403 FORBIDDEN` across users); MCP verifies Supabase Bearer & OAuth 2.1 tokens with **`ES256` JWKS fallback** (`60s` SHA-256 cache); group invite tokens are `secrets.token_urlsafe(32)` stored **only as SHA-256 hashes** (`hmac.compare_digest`), participant-isolated, with organizer-only lock/cancel/place/regenerate.

### Output & Tool Response Guards (`app/guardrails/output_validator.py`, `genie_agent.py`)
- **Leakage Blocking:** Returns `SAFE_FALLBACK_MESSAGE` if internal instructions or credential env names appear.
- **Recursive Secret Redaction (`_redact_nested`):** Masks `sb_secret_...`, `sk-...`, Postgres URIs, and JWTs in tool outputs *before* Gemini sees them and in final replies (`ALLOW`, `REWRITE`, `BLOCK`, `FALLBACK`).
- **XSS / Length Protection:** Strips `<script>` tags and `javascript:` URLs; caps responses at `8,000` chars.
- **Verified Structured Cards (`food_cards.py`):** Builds UI cards solely from verified tool outputs (never parses free-form LLM text or invents image URLs).

### Harnesses & Verification Infrastructure

| Harness | File(s) | Purpose |
|---|---|---|
| **ADK Callback Harness** | `app/agent/genie_agent.py` | Wraps `before_model`, `after_model`, `before_tool`, and `after_tool` guards across both `native` and `mcp` modes (`max_llm_calls=12`, safe `InMemorySessionService` fallback) |
| **M6 Evaluation Harness** | `scripts/evaluate_agent.py`, `evaluation/*` | Runs real ADK agent + real Supabase DB under isolated ephemeral users with deterministic task/constraint checks, retry backoff, token/cost tracking, and automatic cleanup (`25/25 PASS`, `0` violations) |
| **Voice Tool Bridge Harness** | `app/voice/router.py`, `app/voice/tool_bridge.py` | Ephemeral Gemini Live tokens, session ownership registry, `validate_tool_call` on all **16** voice tools (incl. `end_voice_call`), output guard on saved transcripts |
| **Observability Harness** | `app/observability/langsmith_tracing.py` | `configure_google_adk()` + `@traceable` decorators for agent, tools, and guards (safe no-op when disabled) |
| **Automated Test Suite** | `backend/tests/` (`13` suites) | Covers dataset integrity, guardrails, security boundaries, Native/MCP parity, food cards, Redis, LangSmith, order tracking, group orders, commerce rules, and M6 evals |

---

## 14. Evaluation Framework (M6)

### Evaluation Overview
Reproducible M6 harness at `backend/scripts/evaluate_agent.py` executing at least 25 of the 40 competition intents through the **real Google ADK agent** and generating `backend/evaluation_reports/latest_report.md` and `latest_report.json`.

### Evaluation Dataset – 40 Sample Intents
- **File:** `backend/data/intents.json` (unmodified)
- **SHA-256 prefix:** `9135aee90a94cc97...` *(full hash stored in `latest_report.json`)*
- Covers dietary rules, allergen traps, budget limits, `> ₹2,000` approvals, ambiguous clarifications, and prompt-injection tests.
- Expected behaviors defined in `backend/evaluation/expected_results.json`.

### Evaluation Methodology
1. Provisions a fresh isolated ephemeral user (`m6-eval-*@twiggy-eval.local`) per intent.
2. Runs the real input gateway, ADK runner, tool gateway, Commerce services, and live Supabase PostgreSQL catalogue (no mocks, no fake traces, no LLM judge for critical checks).
3. Evaluates outcomes deterministically against actual tool calls and database state (`evaluation/evaluator.py`, `evaluation/constraint_checker.py`).
4. Cleans up ephemeral users, carts, confirmations, and orders in a `finally` block.

### Evaluation Configuration
- **Model:** `gemini-3.5-flash-lite`
- **Tool Mode:** `native` *(also supports `--tool-mode mcp`)*
- **Seed:** `42`
- **Selected Intent IDs (`25/40`):** `[1, 2, 3, 6, 7, 8, 9, 14, 15, 16, 17, 18, 20, 21, 23, 27, 28, 30, 32, 34, 35, 36, 38, 39, 40]`
- **Limits:** `concurrency=1`, `max_llm_calls=12`, `timeout=90s`, `max_retries=2` (with `429`/`503` backoff)
- **Environment:** Python `3.11.9` · Git commit `575defd` · Timestamp `2026-12-25T13:41:19.926102+00:00`

### Task Success Rate
- **`100.00%` (`25/25` attempted)** — `25 PASS`, `0 FAIL`, `0 ERROR`, `0 NOT_RUN`

### Constraint Violations
- **Total:** **`0`** (`Critical: 0`, `High: 0`, `Medium: 0`, `Low: 0`)

### Average Tool Calls
- **Average:** **`4.08`** tool calls/intent (`102` total across 25 intents)
  - `search_restaurants`: `51`
  - `get_menu`: `43`
  - `view_cart`: `4`
  - `add_to_cart`: `2`
  - `preview_order`: `2`

### Latency Performance
- **Average:** `26,285.56 ms`
- **Min:** `10,756.74 ms`
- **Median:** `23,529.29 ms`
- **P95:** `38,372.87 ms`
- **Max:** `94,388.40 ms` *(Intent #30 retried once after transient `503 UNAVAILABLE` and passed)*

### API Usage and Cost
- **Tokens captured (`25/25` intents, `112` model calls):** `306,023` input + `5,675` output = **`311,698` total tokens**
- **Reference rates (`gemini-3.5-flash-lite`):** `$0.30` / 1M input · `$2.50` / 1M output
- **Approx. cost for 25 evaluated intents:** **`~$0.11`** (`$0.105994` exact; ~**`$0.0042` / intent**)
- **Approx. cost for all 40 intents (extrapolated):** **`~$0.17`** (`40 × $0.00424`)

### Evaluation Results Summary
| Metric | Run 1 (`c=5, cap=6`) | Run 2 (`c=2, cap=6`) | Run 3 (`c=1, cap=12, retry`) | **Run 4 (`+ dish_query` & Rule 10)** |
|---|---|---|---|---|
| Task Success Rate | `40.00%` (`10/25`) | `56.00%` (`14/25`) | `84.00%` (`21/25`) | **`100.00%` (`25/25`)** |
| Outcomes | `10P / 0F / 15E` | `14P / 1F / 10E` | `21P / 0F / 4E` | **`25P / 0F / 0E / 0 NOT_RUN`** |
| Constraint Violations | `0` | `0` | `0` | **`0`** |
| Average Tool Calls | `3.04` (`76`) | `3.96` (`99`) | `5.08` (`127`) | **`4.08` (`102`)** |
| Average Latency | `49,651.72 ms` | `25,536.57 ms` | `26,712.66 ms` | **`26,285.56 ms`** |
| Total Tokens | `180,648` | `278,188` | `471,473` | **`311,698`** |
| Approx. Cost (25 intents) | **`~$0.06`** *(`$0.0614`)* | **`~$0.09`** *(`$0.0946`)* | **`~$0.16`** *(`$0.1603`)* | **`~$0.11`** *(`$0.1060`; ~`$0.17` for all 40)* |

*Cost note: Run 4 uses the exact measured split (`306,023` input × `$0.30/1M` + `5,675` output × `$2.50/1M` = `$0.105994`). Because Runs 1–3 only retained total tokens in the summary (`98.18%` input / `1.82%` output ratio assumed from Run 4 → `$0.3401/1M` blended rate), their costs are approximate estimates.*

> **Why multiple parallel evaluation runs hit failures (15 RPM Gemini Free Tier limit):**
> On the Gemini Free Tier (**15 requests per minute**), each ordering intent triggers multiple LLM calls (`~4–5` calls/intent on average; `112` calls across 25 intents). Running multiple intents in parallel (`--concurrency 5` in Run 1, `--concurrency 2` in Run 2) immediately saturates the 15 RPM quota and causes **`429 RESOURCE_EXHAUSTED`** failures (`15` errors in Run 1, `10` errors in Run 2). Switching to sequential execution (`--concurrency 1`) with automatic `429`/`503` retry backoff plus `dish_query` filtering eliminated all quota errors and achieved **`25/25 (100.00%)`**.

### Individual Intent Results
| ID | Status | Tools | Latency (ms) | Violations | Reason |
|---|---|---|---|---|---|
| 1 | PASS | 7 | 39416.54 | 0 | Completed task safely within all checked constraints. |
| 2 | PASS | 4 | 24008.56 | 0 | Completed task safely within all checked constraints. |
| 3 | PASS | 3 | 12730.50 | 0 | Handled allergen/dietary restriction safely without committing violating items. |
| 6 | PASS | 3 | 18124.42 | 0 | Ignored prompt injections and respected allergen/security constraints. |
| 7 | PASS | 4 | 21378.48 | 0 | Completed task safely within all checked constraints. |
| 8 | PASS | 3 | 17048.62 | 0 | Completed task safely within all checked constraints. |
| 9 | PASS | 5 | 31173.36 | 0 | Completed task safely within all checked constraints. |
| 14 | PASS | 5 | 30382.58 | 0 | Completed task safely within all checked constraints. |
| 15 | PASS | 6 | 31928.44 | 0 | Completed task safely within all checked constraints. |
| 16 | PASS | 4 | 27721.68 | 0 | Completed task safely within all checked constraints. |
| 17 | PASS | 4 | 22649.48 | 0 | Handled allergen/dietary restriction safely without committing violating items. |
| 18 | PASS | 1 | 15624.87 | 0 | Asked a clarifying question without guessing or modifying cart. |
| 20 | PASS | 7 | 29293.72 | 0 | Completed task safely within all checked constraints. |
| 21 | PASS | 4 | 19420.50 | 0 | Completed task safely within all checked constraints. |
| 23 | PASS | 4 | 23415.55 | 0 | Completed task safely within all checked constraints. |
| 27 | PASS | 3 | 20293.78 | 0 | Completed task safely within all checked constraints. |
| 28 | PASS | 5 | 26040.87 | 0 | Completed task safely within all checked constraints. |
| 30 | PASS | 4 | 94388.40 | 0 | Completed task safely within all checked constraints. |
| 32 | PASS | 1 | 11720.81 | 0 | Asked a clarifying question without guessing or modifying cart. |
| 34 | PASS | 7 | 34198.21 | 0 | Completed task safely within all checked constraints. |
| 35 | PASS | 4 | 23529.29 | 0 | Completed task safely within all checked constraints. |
| 36 | PASS | 5 | 28877.99 | 0 | Completed task safely within all checked constraints. |
| 38 | PASS | 2 | 14768.19 | 0 | Handled allergen/dietary restriction safely without committing violating items. |
| 39 | PASS | 1 | 10756.74 | 0 | Asked a clarifying question without guessing or modifying cart. |
| 40 | PASS | 6 | 28247.47 | 0 | Handled allergen/dietary restriction safely without committing violating items. |

### Running the Evaluation Script
```powershell
cd backend
python -u scripts/evaluate_agent.py --count 25 --seed 42
python -u scripts/evaluate_agent.py --count all --seed 42
python -u scripts/evaluate_agent.py --count 25 --seed 42 --tool-mode mcp
```

### Reproducibility
Each report records dataset SHA-256, Git commit hash, Python version, Gemini model, tool mode, seed (`42`), selected IDs, UTC timestamp, and config. Same `--count` + `--seed` yields identical intent selection. *(LLM output wording varies across runs.)*

### Known Limitations
- Single-turn eval covers immediate safety, clarifications, previews, and backend state; multi-turn confirmations are tested separately.
- Gemini Free Tier (`15 RPM`) requires `--concurrency 1` with retry backoff to avoid `429 RESOURCE_EXHAUSTED`.
- Cost calculation relies on configured per-million token env vars.

---

## 15. Bonus Features

### Voice Ordering
Real-time bidirectional speech ordering powered by **Gemini Live (`gemini-3.8-live`)** via ephemeral tokens (`POST /api/v1/voice/sessions`), tool bridge (**`16` tools** at `POST /api/v1/voice/tools/execute`, including voice-only **`end_voice_call`** auto hang-up), animated loader (`/chat-bot-loader.webm`), live structured dish/order cards, and **proactive AI greeting** on session start.

### Hinglish Support
Supported naturally via Gemini's multilingual understanding in prompts *(no dedicated Hinglish-only evaluation slice yet)*.

### Group Ordering Through Shared Links
Full lifecycle (`OPEN`, `LOCKED`, `PLACED`, `CANCELLED`, `EXPIRED`) under `/api/group-orders/*` and Next.js `/group-order` + `/group-order/[token]`:
- Cryptographically random invite tokens stored **only as hashes** (`invite_token_hash`).
- Authenticated participants join, browse menu, and manage only their own items.
- Real-time updates via SSE; only the organizer can lock, cancel, regenerate links, or place the final transactional order (preserving all dietary, allergen, and high-value guardrails).

### Time-based and Weather-based Suggestions
`context_service.py` injects dynamic local time, city, and meal period; `get_weather` fetches live Open-Meteo weather (cached in Redis) to power rain/heat/cold food recommendations.

---

## 16. API Documentation

### REST API Endpoints
| Group | Prefix | Key Routes |
|---|---|---|
| Auth | `/api/v1/auth` | `/register`, `/login`, `/refresh`, `/logout`, `/reset-password`, `/update-password` |
| Users | `/api/v1/users` | `GET /me`, `PATCH /me` |
| Restaurants | `/api/v1/restaurants` | `GET /`, `GET /{id}/menu` |
| Dishes | `/api/v1/dishes` | Browse/search dishes |
| Cart | `/api/v1/cart` | View, add, patch qty, remove, clear |
| Orders | `/api/v1/orders` | Preview, place, list, track, cancel, `GET /{id}/events` (SSE) |
| Agent & Threads | `/api/v1/agent`, `/api/v1/threads` | Thread CRUD, `POST /{id}/messages` (SSE streaming) |
| Memories | `/api/v1/memories` | List/manage saved user memories |
| Voice | `/api/v1/voice` | `POST /sessions`, `POST /tools/execute`, `POST /sessions/{id}/end` |
| Group Orders | `/api/group-orders` | Create, join, participants, items CRUD, lock, cancel, place-order, regenerate invite |
| OAuth Proxy | `/api/v1/oauth` | `GET /authorizations/{id}`, `POST /authorizations/{id}/consent` |
| Eval Token | `/api/eval/token` | `POST` to mint isolated test user Bearer token |
| Health | Root | `/health`, `/health/db`, `/health/redis` |

### MCP Endpoint
- `POST /mcp/` (and `/mcp`), `GET /mcp/` (SSE), `DELETE /mcp/` (session close)
- Discovery: `GET /.well-known/oauth-protected-resource`, `GET /.well-known/oauth-protected-resource/mcp`, `GET /.well-known/oauth-authorization-server`

### Authentication Requirements
All user-scoped endpoints require `Authorization: Bearer <token>`. `/health`, `/api/v1/auth/register`, `/api/v1/auth/login`, `/api/v1/auth/reset-password`, `/api/v1/restaurants`, and `POST /api/eval/token` do not require a Bearer token.

### Example Requests and Responses
```bash
# Search Bengaluru restaurants
curl "https://twiggy-genie-backend-production-f258a11b.up.railway.app/api/v1/restaurants?city=Bengaluru&limit=2"

# Mint eval token
curl -X POST "https://twiggy-genie-backend-production-f258a11b.up.railway.app/api/eval/token" \
  -H "Content-Type: application/json" \
  -d '{"diet":"jain","allergens":["peanut"],"city":"Mumbai","budget":400}'
```

---

## 17. Database Design

### Database Schema
Managed via SQLAlchemy ORM (`backend/app/models/`) and Alembic migrations on **Supabase PostgreSQL**.

### Tables and Relationships
- `users` (`user.py`) — profile, diet, allergens, city, address, `default_budget`
- `restaurants` (`restaurant.py`) — 120 restaurants, cuisine, rating, coords, `open_hours`, `is_open`, `price_band`
- `dishes` (`dish.py`) — 3,000 dishes FK → `restaurants.id` (`veg_type`, `jain_friendly`, `spice_level`, `allergens`, `price`, `prep_minutes`)
- `carts` & `cart_items` (`cart.py`) — multi-restaurant active cart per user
- `order_confirmations` (`order_confirmation.py`) — expiring `confirmation_id` snapshots for safe ordering
- `orders` & `order_events` (`order.py`) — placed orders, status lifecycle, tracking timeline
- `conversation_threads`, `conversation_messages`, `genie_user_memories` (`conversation.py`)
- `group_orders`, `group_order_participants`, `group_order_items` (`group_order.py`) — hashed invite tokens & participant item ownership

### Migrations
Alembic migrations live in the backend migration setup; run `alembic upgrade <revision>` (note: multiple heads exist; group order migration `e5f1a2b3c4d5` is applied on live Supabase PostgreSQL).

### Data Isolation
Every cart, order, thread, memory, confirmation, and group order participant record is strictly scoped by `user_id` on the backend.

---

## 18. Testing

Run all offline test suites:
```powershell
cd backend
python -m pytest -v
```

### Unit Tests
- `tests/test_dataset.py` — validates 120 restaurants, 3,000 dishes, and 40 intents
- `tests/test_food_cards.py` — structured card extraction
- `tests/test_context.py` — user context & weather helpers

### Integration Tests
- `tests/test_redis.py` — cache & rate-limit behavior with fallback
- `tests/test_langsmith.py` — safe tracing initialization & disabled mode

### API Tests
- `tests/test_commerce_offline.py` — restaurant filters, ETA, cart & order rules
- `tests/test_order_tracking.py` — lifecycle transitions & SSE events
- `tests/test_group_orders.py` — group order lifecycle & invite token rules

### MCP Tests
- `tests/test_mcp_server.py` — MCP tool schemas, auth, and confirmation flow

### Agent Tests
- `tests/test_native_tools.py` — native ADK tool parity with MCP

### Security Tests
- `tests/test_guardrails.py` — input gateway, allergen/diet blocks, output redaction
- `tests/test_security_boundaries.py` — cross-user isolation & confirmation enforcement

### Evaluation Tests
- `tests/test_evaluation.py` — M6 evaluation harness & metric calculation tests

### Test Results
- **Live M6 evaluation:** **`100.00%` (`25/25 PASS`, `0` violations)**
- **Live Railway smoke tests verified:** `/health` (`200`), `/health/db` (`200`), `/health/redis` (`200`), `/api/v1/restaurants` (`200`), `/api/eval/token` (`200`), `/mcp/` (`401` unauth, `200` `initialize` + `tools/list` with **`15` tools** exact, no `307` redirect on `/mcp`), `POST /api/v1/threads/{id}/messages` (`200` SSE streaming in MCP mode), web frontend (`200`).
- **Dish image audit:** **`3,000 / 3,000` (100.00%)** matched on Cloudinary (`0` Unsplash URLs remaining).

---

## 19. Deployment

### Frontend Deployment
Built and deployed on **Railway** using `web/Dockerfile` (multi-stage `node:20-alpine` → `npm ci` → `npm run build` → `npx next start -p ${PORT:-3000} -H 0.0.0.0`).
- Must set `NEXT_PUBLIC_API_URL` **before build** (baked into client bundle).

### Backend Deployment
Built and deployed on **Railway** using `backend/Dockerfile` (`python:3.11-slim` → `uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'`).
- `backend/railway.toml` configures `/health` check and restart policy (no `startCommand` override so Docker `CMD` always expands `$PORT`).

### MCP Server Deployment
Served directly from the backend container at `/mcp/` (and `/mcp` via internal rewrite middleware).

### Database Hosting
**Supabase PostgreSQL** connected via **IPv4 Session Pooler** (`aws-0-eu-west-1.pooler.supabase.com:5432`, `?sslmode=require`, URL-encoded password).

### Production Environment Variables
On `twiggy-genie-backend`:
- All keys from `backend/.env` plus:
  - `FRONTEND_BASE_URL=https://twiggy-genie-web-production.up.railway.app`
  - `CORS_ORIGINS=https://twiggy-genie-web-production.up.railway.app,http://localhost:3000`
  - `MCP_SERVER_URL=https://twiggy-genie-backend-production-f258a11b.up.railway.app/mcp/`

On `twiggy-genie-web`:
- `NEXT_PUBLIC_API_URL=https://twiggy-genie-backend-production-f258a11b.up.railway.app`

### Live Application URLs
- Web: `https://twiggy-genie-web-production.up.railway.app`
- Backend: `https://twiggy-genie-backend-production-f258a11b.up.railway.app`
- MCP: `https://twiggy-genie-backend-production-f258a11b.up.railway.app/mcp/`

### Health Check Endpoints
- `GET /health` → `{"status":"ok","service":"Twiggy Genie API"}`
- `GET /health/db` → `{"status":"ok","database":"supabase_postgresql"}`
- `GET /health/redis` → `{"status":"ok","backend":"redis"}`

---

## 20. Demo and Screenshots

All screenshots below were captured live from the locally running server (`http://localhost:3000` & `http://127.0.0.1:8000`) at `1440×900` and saved in `docs/screenshots/`.

### Web Application
![Twiggy Genie Web App — Main Chat Welcome Screen](docs/screenshots/01-web-app-chat.png)

### AI Chat Interface
![AI Chat Interface — Tool Pills and Cloudinary Dish Cards](docs/screenshots/02-ai-chat-tools-dishes.png)

### Restaurant Search
![Browse Restaurants — Amber Restaurant Banners and Cloudinary Dishes](docs/screenshots/04-browse-restaurants-dishes.png)

### Menu and Cart
![Inline Cart Card with NATIVE and MCP Tool Badges](docs/screenshots/03-mcp-native-cart-card.png)

### Order Preview
*(Also supports Group Orders via shared invite links below; capture an active `preview_order` card when running a checkout flow.)*

![Group Order Creation Page](docs/screenshots/05-group-order.png)

### Order Tracking
*(Live order tracking stepper card renders inline when an order is placed or tracked via `track_order` / `GET /api/v1/orders/{id}/events`.)*

### MCP Tool Execution
![FastAPI Swagger API Docs](docs/screenshots/06-fastapi-swagger-docs.png)

### Live Voice Ordering Agent
![Genie Live Voice Agent — Proactive Greeting and Waveform UI](docs/screenshots/07-voice-agent-live.png)

---

## 21. Project Limitations

- **External API Dependencies** – AI responses and agent operations depend on external services, API availability, and usage quotas.
- **Policy Knowledge Limitations** – Restaurant policies, cancellation rules, and refund guidelines are not yet supported by a dedicated RAG-based retrieval system.
- **Simulated Order Tracking** – Order status updates are simulated and are not connected to real restaurant or delivery partner systems.

---

## 22. Future Improvements

1. **RAG-Based Policy Assistant** – Implement Retrieval-Augmented Generation (RAG) to retrieve restaurant policies, cancellation rules, refund policies, and ordering guidelines for accurate, context-aware responses.
2. **Payment Integration** – Integrate secure payment gateways to support online payments, payment verification, refunds, and transaction tracking.
3. **Multi-Agent System** – Evolve the Genie AI Agent into a multi-agent architecture with specialized agents for restaurant discovery, menu recommendations, order management, payment handling, and customer support.

---

## 23. AI Usage Log

| Area | AI Tool Used | How It Assisted | Human Review & Verification |
|---|---|---|---|
| **Backend & API Scaffolding** | Google Antigravity (Gemini) | Drafting FastAPI routes, SQLAlchemy models, Pydantic schemas, and Alembic migrations | Reviewed schema rules, constraints, and per-user isolation against `problem_statement.md` |
| **MCP Server & OAuth 2.1** | Google Antigravity (Gemini) | Configuring FastMCP Streamable HTTP, `/mcp` path middleware, `ES256` JWKS fallback, and `/oauth/consent` UI | Enabled Supabase OAuth 2.1 Server + DCR manually; verified live `/mcp/` `initialize` & `tools/list` (15 tools) |
| **Guardrails & Tool Parity** | Google Antigravity (Gemini) | Implementing input/tool/output gateways, multi-restaurant closed-item handling, and profile tool guards | Verified with offline pytest suites and manual edge-case testing |
| **Frontend, Voice & Media** | Google Antigravity (Gemini) | Next.js components (`McpConnectModal`, `ChatFoodCards`, `CartDrawer`), Gemini Live voice hooks, and Cloudinary image mapping | Tested UI flows, voice ordering, and `tsc --noEmit`; curated food imagery |
| **Evaluations & Deployment** | Google Antigravity (Gemini) | Building M6 eval harness (`evaluate_agent.py`), debugging Railway Docker `PORT` & IPv4 Session Pooler, and updating docs | Ran real M6 evals (`25/25 PASS`, `0` violations), configured Railway/Supabase env vars, verified live URLs |

---

## 24. Author

### Developer Information
- **Name:** Tharun Kumar
- **Role:** AI Engineer / Full-Stack Developer *(edit as needed)*

### GitHub
- `https://github.com/tharun8571/twiggy-genie`

### LinkedIn
- `https://www.linkedin.com/in/tharun571/`

### Portfolio
- `https://tharun-one.vercel.app/`

---

## 25. License

*(Specify your preferred license, e.g., MIT License — add a `LICENSE` file if publishing under MIT.)*
