import uuid
import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import AppError
from app.main import app
from app.models.dish import Dish
from app.models.user import User
from app.services.delivery_service import estimate_delivery_eta, haversine_km
from app.services.dietary_service import is_dish_allowed_for_diet, normalize_allergens


def _make_dish(veg_type: str = "veg", jain_friendly: bool = False, allergens: list[str] | None = None) -> Dish:
    return Dish(
        id="D0001",
        restaurant_id="R001",
        name="Test Dish",
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        spice_level=2,
        allergens=allergens or [],
        price=250,
        prep_minutes=15,
        rating=4.5,
    )


def test_dietary_veg_rules() -> None:
    assert is_dish_allowed_for_diet(_make_dish("veg"), "veg")[0] is True
    assert is_dish_allowed_for_diet(_make_dish("egg"), "veg")[0] is False
    assert is_dish_allowed_for_diet(_make_dish("nonveg"), "veg")[0] is False


def test_dietary_jain_rules() -> None:
    assert is_dish_allowed_for_diet(_make_dish("veg", jain_friendly=True), "jain")[0] is True
    assert is_dish_allowed_for_diet(_make_dish("veg", jain_friendly=False), "jain")[0] is False
    assert is_dish_allowed_for_diet(_make_dish("egg", jain_friendly=True), "jain")[0] is False


def test_dietary_eggetarian_and_nonveg_rules() -> None:
    assert is_dish_allowed_for_diet(_make_dish("veg"), "eggetarian")[0] is True
    assert is_dish_allowed_for_diet(_make_dish("egg"), "eggetarian")[0] is True
    assert is_dish_allowed_for_diet(_make_dish("nonveg"), "eggetarian")[0] is False
    assert is_dish_allowed_for_diet(_make_dish("nonveg"), "nonveg")[0] is True


def test_allergen_normalization() -> None:
    assert normalize_allergens([" Peanut ", "DAIRY", ""]) == {"peanut", "dairy"}


def test_delivery_eta_with_and_without_coords() -> None:
    est = estimate_delivery_eta([10, 25, 15], 13.0, 77.6)
    assert est["preparation_minutes"] == 25
    assert est["eta_is_estimated"] is True
    assert est["distance_km"] is None

    exact = estimate_delivery_eta([10, 20], 13.0, 77.6, 13.05, 77.62)
    assert exact["preparation_minutes"] == 20
    assert exact["eta_is_estimated"] is False
    assert exact["distance_km"] is not None and exact["distance_km"] > 0
    assert haversine_km(13.0, 77.6, 13.0, 77.6) == 0.0


def test_protected_endpoints_require_auth() -> None:
    client = TestClient(app)
    assert client.get("/api/v1/cart").status_code == 401
    assert client.get("/api/v1/orders").status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/users/me").status_code == 401


def test_health_and_openapi_docs() -> None:
    client = TestClient(app)
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    openapi = client.get("/openapi.json").json()
    assert "/api/eval/token" in openapi["paths"]
    assert "/api/v1/orders/preview" in openapi["paths"]
    assert "/api/v1/orders/place" in openapi["paths"]
