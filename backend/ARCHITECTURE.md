# Twiggy Genie — Architecture (Step 1)

## System Architecture

```mermaid
flowchart LR
    Client["FastAPI Client / Future MCP"] --> API["FastAPI App (app/main.py)"]
    API --> DB["SQLAlchemy 2.0 Engine (app/core/database.py)"]
    DB -->|SSL / psycopg| Supabase["Supabase PostgreSQL"]
    Seeder["scripts/seed_data.py"] -->|Pydantic Validation + Upsert| Supabase
    Alembic["Alembic Migrations"] -->|DDL| Supabase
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
```

## Security & Design Decisions
- **Supabase PostgreSQL Only**: No SQLite fallback; `app/core/config.py` rejects `sqlite://` URLs.
- **Untrusted Dataset Text**: Restaurant `description` fields (which include prompt-injection test cases) are stored as plain `TEXT` and never executed or interpreted.
- **Idempotent Seeding**: `scripts/seed_data.py` uses PostgreSQL `ON CONFLICT (id) DO UPDATE` inside a single transaction.
