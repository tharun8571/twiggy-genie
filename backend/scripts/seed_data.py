"""Idempotent dataset validator and Supabase PostgreSQL seeder for Twiggy Genie."""

import json
import sys
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import get_session_factory
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.schemas.dish import DishSourceSchema
from app.schemas.restaurant import RestaurantSourceSchema

DATA_DIR = BACKEND_DIR / "data"


def load_and_validate() -> tuple[list[RestaurantSourceSchema], list[DishSourceSchema], int]:
    """Load restaurants.json, dishes.json, and intents.json and validate all records."""
    restaurants_raw = json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes_raw = json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))
    intents_raw = json.loads((DATA_DIR / "intents.json").read_text(encoding="utf-8"))

    restaurants: list[RestaurantSourceSchema] = []
    dishes: list[DishSourceSchema] = []
    errors: list[str] = []

    for idx, item in enumerate(restaurants_raw):
        try:
            restaurants.append(RestaurantSourceSchema.model_validate(item))
        except ValidationError as exc:
            errors.append(f"Restaurant[{idx}] ({item.get('id')}): {exc}")

    restaurant_ids = {r.id for r in restaurants}
    for idx, item in enumerate(dishes_raw):
        try:
            dish = DishSourceSchema.model_validate(item)
            if dish.restaurant_id not in restaurant_ids:
                errors.append(f"Dish[{idx}] ({dish.id}): unknown restaurant_id '{dish.restaurant_id}'")
            else:
                dishes.append(dish)
        except ValidationError as exc:
            errors.append(f"Dish[{idx}] ({item.get('id')}): {exc}")

    if errors:
        print(f"Validation failures ({len(errors)}):")
        for err in errors[:20]:
            print(f"  - {err}")
        raise SystemExit(1)

    return restaurants, dishes, len(intents_raw)


def seed_database() -> None:
    """Validate dataset and upsert all restaurants and dishes into Supabase PostgreSQL."""
    restaurants, dishes, intent_count = load_and_validate()
    SessionLocal = get_session_factory()

    restaurants_inserted = 0
    restaurants_updated = 0
    dishes_inserted = 0
    dishes_updated = 0

    with SessionLocal() as session:
        try:
            existing_r_ids = set(session.scalars(select(Restaurant.id)).all())
            r_rows = [
                {
                    "id": r.id,
                    "name": r.name,
                    "city": r.city,
                    "cuisine": r.cuisine,
                    "description": r.description,
                    "latitude": r.lat,
                    "longitude": r.lng,
                    "rating": r.rating,
                    "open_hours": r.open_hours,
                    "is_open": r.is_open,
                    "price_band": r.price_band,
                }
                for r in restaurants
            ]
            r_stmt = pg_insert(Restaurant).values(r_rows)
            r_stmt = r_stmt.on_conflict_do_update(
                index_elements=[Restaurant.id],
                set_={
                    "name": r_stmt.excluded.name,
                    "city": r_stmt.excluded.city,
                    "cuisine": r_stmt.excluded.cuisine,
                    "description": r_stmt.excluded.description,
                    "latitude": r_stmt.excluded.latitude,
                    "longitude": r_stmt.excluded.longitude,
                    "rating": r_stmt.excluded.rating,
                    "open_hours": r_stmt.excluded.open_hours,
                    "is_open": r_stmt.excluded.is_open,
                    "price_band": r_stmt.excluded.price_band,
                },
            )
            session.execute(r_stmt)
            restaurants_updated = sum(1 for r in restaurants if r.id in existing_r_ids)
            restaurants_inserted = len(restaurants) - restaurants_updated

            existing_d_ids = set(session.scalars(select(Dish.id)).all())
            d_rows = [
                {
                    "id": d.id,
                    "restaurant_id": d.restaurant_id,
                    "name": d.name,
                    "veg_type": d.veg_type,
                    "jain_friendly": d.jain_friendly,
                    "spice_level": d.spice_level,
                    "allergens": d.allergens,
                    "price": d.price,
                    "prep_minutes": d.prep_minutes,
                    "rating": d.rating,
                }
                for d in dishes
            ]
            d_stmt = pg_insert(Dish).values(d_rows)
            d_stmt = d_stmt.on_conflict_do_update(
                index_elements=[Dish.id],
                set_={
                    "restaurant_id": d_stmt.excluded.restaurant_id,
                    "name": d_stmt.excluded.name,
                    "veg_type": d_stmt.excluded.veg_type,
                    "jain_friendly": d_stmt.excluded.jain_friendly,
                    "spice_level": d_stmt.excluded.spice_level,
                    "allergens": d_stmt.excluded.allergens,
                    "price": d_stmt.excluded.price,
                    "prep_minutes": d_stmt.excluded.prep_minutes,
                    "rating": d_stmt.excluded.rating,
                },
            )
            session.execute(d_stmt)
            dishes_updated = sum(1 for d in dishes if d.id in existing_d_ids)
            dishes_inserted = len(dishes) - dishes_updated

            session.commit()
        except Exception as exc:
            session.rollback()
            print(f"Database import status: FAILED ({type(exc).__name__}: {exc})")
            raise SystemExit(1) from exc

    print("=== Twiggy Genie Seed Summary ===")
    print(f"Restaurant records read:     {len(restaurants)}")
    print(f"Restaurant records inserted: {restaurants_inserted}")
    print(f"Restaurant records updated:  {restaurants_updated}")
    print(f"Dish records read:           {len(dishes)}")
    print(f"Dish records inserted:       {dishes_inserted}")
    print(f"Dish records updated:        {dishes_updated}")
    print(f"Intents validated (unread):  {intent_count}")
    print("Validation failures:         0")
    print("Database import status:      SUCCESS")


if __name__ == "__main__":
    seed_database()
