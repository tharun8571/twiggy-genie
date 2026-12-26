from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.user import User
from app.services.dietary_service import normalize_allergens

EDITABLE_PROFILE_FIELDS = ("address", "allergens", "default_budget", "diet", "city")
ALLOWED_DIETS = frozenset({"veg", "jain", "eggetarian", "nonveg"})


def get_profile_snapshot(user: User) -> dict:
    """Return user profile summary with editable fields clearly identified."""
    return {
        "name": user.name,
        "city": user.city,
        "diet": user.diet,
        "address": user.address,
        "allergens": sorted(normalize_allergens(user.allergens)),
        "default_budget": float(user.default_budget) if user.default_budget is not None else None,
        "editable_fields": list(EDITABLE_PROFILE_FIELDS),
        "read_only_fields": ["name", "email"],
    }


def update_allowed_profile_fields(
    db: Session,
    user: User,
    *,
    address: str | None = None,
    allergens: list[str] | None = None,
    default_budget: float | None = None,
    diet: str | None = None,
    city: str | None = None,
) -> dict:
    """Update ONLY address, allergens, default_budget, diet, or city for the authenticated user."""
    updated_fields: list[str] = []

    if address is not None:
        cleaned_address = address.strip()
        if len(cleaned_address) < 3:
            raise AppError(
                status_code=422,
                code="INVALID_ADDRESS",
                message="Delivery address must be at least 3 characters.",
            )
        user.address = cleaned_address
        updated_fields.append("address")

    if allergens is not None:
        user.allergens = sorted(normalize_allergens(allergens))
        updated_fields.append("allergens")

    if default_budget is not None:
        if default_budget < 0:
            raise AppError(
                status_code=422,
                code="INVALID_BUDGET",
                message="Default budget must be non-negative.",
            )
        user.default_budget = default_budget
        updated_fields.append("default_budget")

    if diet is not None:
        cleaned_diet = diet.strip().lower()
        if cleaned_diet not in ALLOWED_DIETS:
            raise AppError(
                status_code=422,
                code="INVALID_DIET",
                message="Diet must be one of: veg, jain, eggetarian, nonveg.",
            )
        user.diet = cleaned_diet
        updated_fields.append("diet")

    if city is not None:
        cleaned_city = city.strip()
        if len(cleaned_city) < 2:
            raise AppError(
                status_code=422,
                code="INVALID_CITY",
                message="City/location must be at least 2 characters.",
            )
        user.city = cleaned_city
        updated_fields.append("city")

    if not updated_fields:
        raise AppError(
            status_code=422,
            code="NO_EDITABLE_FIELDS",
            message="Provide at least one editable field: address, allergens, default_budget, diet, or city.",
        )

    db.commit()
    db.refresh(user)
    snapshot = get_profile_snapshot(user)
    snapshot["updated_fields"] = updated_fields
    return snapshot
