import json
from collections import Counter
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.schemas.dish import DishSourceSchema
from app.schemas.restaurant import RestaurantSourceSchema
from app.schemas.user import UserProfileSchema

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def restaurants_raw() -> list[dict]:
    return json.loads((DATA_DIR / "restaurants.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def dishes_raw() -> list[dict]:
    return json.loads((DATA_DIR / "dishes.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def intents_raw() -> list[dict]:
    return json.loads((DATA_DIR / "intents.json").read_text(encoding="utf-8"))


def test_dataset_files_readable() -> None:
    expected = [
        "restaurants.json",
        "restaurants.csv",
        "dishes.json",
        "dishes.csv",
        "intents.json",
        "README.md",
    ]
    for filename in expected:
        path = DATA_DIR / filename
        assert path.exists() and path.stat().st_size > 0, f"Missing or empty: {filename}"


def test_restaurant_record_count(restaurants_raw: list[dict]) -> None:
    assert len(restaurants_raw) == 120


def test_dish_record_count(dishes_raw: list[dict]) -> None:
    assert len(dishes_raw) == 3000


def test_intent_count(intents_raw: list[dict]) -> None:
    assert len(intents_raw) == 40


def test_no_duplicate_restaurant_ids(restaurants_raw: list[dict]) -> None:
    ids = [r["id"] for r in restaurants_raw]
    assert len(ids) == len(set(ids))


def test_no_duplicate_dish_ids(dishes_raw: list[dict]) -> None:
    ids = [d["id"] for d in dishes_raw]
    assert len(ids) == len(set(ids))


def test_original_id_preservation(restaurants_raw: list[dict], dishes_raw: list[dict]) -> None:
    expected_r_ids = {f"R{i:03d}" for i in range(1, 121)}
    expected_d_ids = {f"D{i:04d}" for i in range(1, 3001)}
    assert {r["id"] for r in restaurants_raw} == expected_r_ids
    assert {d["id"] for d in dishes_raw} == expected_d_ids


def test_no_missing_restaurant_references(
    restaurants_raw: list[dict], dishes_raw: list[dict]
) -> None:
    r_ids = {r["id"] for r in restaurants_raw}
    missing = [d["id"] for d in dishes_raw if d["restaurant_id"] not in r_ids]
    assert not missing, f"Dishes with missing restaurant_id: {missing[:5]}"


def test_25_dishes_per_restaurant(dishes_raw: list[dict]) -> None:
    counts = Counter(d["restaurant_id"] for d in dishes_raw)
    assert len(counts) == 120
    assert all(count == 25 for count in counts.values())


def test_all_restaurants_and_dishes_validate_with_pydantic(
    restaurants_raw: list[dict], dishes_raw: list[dict]
) -> None:
    for r in restaurants_raw:
        RestaurantSourceSchema.model_validate(r)
    for d in dishes_raw:
        DishSourceSchema.model_validate(d)


def test_invalid_allergen_format_rejected() -> None:
    with pytest.raises(ValidationError):
        DishSourceSchema.model_validate(
            {
                "id": "D0001",
                "restaurant_id": "R001",
                "name": "Test Dish",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": 2,
                "allergens": "peanuts",
                "price": 100,
                "prep_minutes": 15,
                "rating": 4.2,
            }
        )


def test_invalid_diet_value_rejected() -> None:
    with pytest.raises(ValidationError):
        UserProfileSchema.model_validate({"diet": "carnivore"})


@pytest.mark.parametrize("bad_spice", [-1, 6])
def test_invalid_spice_level_rejected(bad_spice: int) -> None:
    with pytest.raises(ValidationError):
        DishSourceSchema.model_validate(
            {
                "id": "D0001",
                "restaurant_id": "R001",
                "name": "Test Dish",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": bad_spice,
                "allergens": [],
                "price": 100,
                "prep_minutes": 15,
                "rating": 4.2,
            }
        )


def test_negative_price_rejected() -> None:
    with pytest.raises(ValidationError):
        DishSourceSchema.model_validate(
            {
                "id": "D0001",
                "restaurant_id": "R001",
                "name": "Test Dish",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": 2,
                "allergens": [],
                "price": -10,
                "prep_minutes": 15,
                "rating": 4.2,
            }
        )


def test_negative_prep_minutes_rejected() -> None:
    with pytest.raises(ValidationError):
        DishSourceSchema.model_validate(
            {
                "id": "D0001",
                "restaurant_id": "R001",
                "name": "Test Dish",
                "veg_type": "veg",
                "jain_friendly": True,
                "spice_level": 2,
                "allergens": [],
                "price": 100,
                "prep_minutes": -5,
                "rating": 4.2,
            }
        )
