from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.dish import Dish
from app.models.user import User


def normalize_allergens(allergens: list[str] | None) -> set[str]:
    """Normalize allergen names for case-insensitive, whitespace-trimmed comparison."""
    if not allergens:
        return set()
    return {a.strip().lower() for a in allergens if a and a.strip()}


def is_dish_allowed_for_diet(dish: Dish, diet: str | None) -> tuple[bool, str | None]:
    """Check whether a dish satisfies the user's dietary preference."""
    if not diet:
        return True, None
    d = diet.strip().lower()
    if d == "veg":
        if dish.veg_type != "veg":
            return False, f"Dish '{dish.name}' ({dish.veg_type}) is not allowed for a veg profile."
    elif d == "jain":
        if dish.veg_type != "veg" or not dish.jain_friendly:
            return (
                False,
                f"Dish '{dish.name}' (veg_type={dish.veg_type}, jain_friendly={dish.jain_friendly}) is not Jain-friendly.",
            )
    elif d == "eggetarian":
        if dish.veg_type not in ("veg", "egg"):
            return (
                False,
                f"Dish '{dish.name}' ({dish.veg_type}) is not allowed for an eggetarian profile.",
            )
    elif d == "nonveg":
        if dish.veg_type not in ("veg", "egg", "nonveg"):
            return False, f"Dish '{dish.name}' has unsupported veg_type '{dish.veg_type}'."
    else:
        return False, f"Unsupported diet '{diet}'."
    return True, None


def find_safe_alternatives(
    db: Session, restaurant_id: str, diet: str | None, user_allergens: set[str], limit: int = 3
) -> list[dict]:
    """Suggest safe alternative dishes from the same restaurant."""
    candidates = db.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id)).all()
    safe: list[dict] = []
    for candidate in candidates:
        ok, _ = is_dish_allowed_for_diet(candidate, diet)
        if not ok:
            continue
        if normalize_allergens(candidate.allergens) & user_allergens:
            continue
        safe.append({"id": candidate.id, "name": candidate.name, "price": float(candidate.price)})
        if len(safe) >= limit:
            break
    return safe


def validate_dish_for_user(db: Session, dish: Dish, user: User) -> None:
    """Enforce dietary and allergen guardrails; raise HTTP 403 with safe alternatives on violation."""
    user_allergens = normalize_allergens(user.allergens)
    dish_allergens = normalize_allergens(dish.allergens)

    diet_ok, diet_reason = is_dish_allowed_for_diet(dish, user.diet)
    if not diet_ok:
        alternatives = find_safe_alternatives(db, dish.restaurant_id, user.diet, user_allergens)
        raise AppError(
            status_code=403,
            code="DIETARY_VIOLATION",
            message=diet_reason or "Dish violates dietary preference.",
            details={"dish_id": dish.id, "diet": user.diet, "safe_alternatives": alternatives},
        )

    matched_allergens = sorted(user_allergens & dish_allergens)
    if matched_allergens:
        alternatives = find_safe_alternatives(db, dish.restaurant_id, user.diet, user_allergens)
        raise AppError(
            status_code=403,
            code="ALLERGEN_VIOLATION",
            message=f"Dish '{dish.name}' contains declared allergen(s): {', '.join(matched_allergens)}.",
            details={
                "dish_id": dish.id,
                "matched_allergens": matched_allergens,
                "safe_alternatives": alternatives,
            },
        )
