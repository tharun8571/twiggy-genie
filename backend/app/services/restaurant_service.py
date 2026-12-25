from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.services.dietary_service import normalize_allergens


def list_restaurants(
    db: Session,
    *,
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = None,
    max_price_band: int | None = None,
    open_only: bool = False,
    veg_only: bool = False,
    q: str | None = None,
    dish_query: str | None = None,
    sort_by: str = "rating",
    sort_order: str = "desc",
    limit: int = 20,
    offset: int = 0,
) -> list[Restaurant]:
    stmt = select(Restaurant)
    if city:
        stmt = stmt.where(Restaurant.city.ilike(f"%{city.strip()}%"))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if max_price_band is not None:
        stmt = stmt.where(Restaurant.price_band <= max_price_band)
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Restaurant.name.ilike(pattern),
                Restaurant.cuisine.ilike(pattern),
                Restaurant.city.ilike(pattern),
            )
        )
    if veg_only:
        veg_rest_ids = select(Dish.restaurant_id).where(Dish.veg_type == "veg").distinct()
        stmt = stmt.where(Restaurant.id.in_(veg_rest_ids))
    if dish_query and dish_query.strip():
        dish_rest_ids = (
            select(Dish.restaurant_id)
            .where(Dish.name.ilike(f"%{dish_query.strip()}%"))
            .distinct()
        )
        stmt = stmt.where(Restaurant.id.in_(dish_rest_ids))

    sort_col = Restaurant.price_band if sort_by == "price_band" else Restaurant.rating
    stmt = stmt.order_by(sort_col.asc() if sort_order == "asc" else sort_col.desc())
    stmt = stmt.limit(limit).offset(offset)
    return list(db.scalars(stmt).all())


def get_restaurant_or_404(db: Session, restaurant_id: str) -> Restaurant:
    restaurant = db.get(Restaurant, restaurant_id)
    if not restaurant:
        raise AppError(status_code=404, code="RESTAURANT_NOT_FOUND", message=f"Restaurant '{restaurant_id}' not found.")
    return restaurant


def list_dishes(
    db: Session,
    *,
    restaurant_id: str | None = None,
    city: str | None = None,
    q: str | None = None,
    veg_type: str | None = None,
    jain_friendly: bool | None = None,
    max_price: float | None = None,
    exclude_allergens: list[str] | None = None,
    max_spice_level: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Dish]:
    stmt = select(Dish)
    if city:
        stmt = stmt.join(Restaurant, Dish.restaurant_id == Restaurant.id).where(
            Restaurant.city.ilike(f"%{city.strip()}%")
        )
    if restaurant_id:
        stmt = stmt.where(Dish.restaurant_id == restaurant_id)
    if q:
        stmt = stmt.where(Dish.name.ilike(f"%{q.strip()}%"))
    if veg_type:
        stmt = stmt.where(Dish.veg_type == veg_type)
    if jain_friendly is not None:
        stmt = stmt.where(Dish.jain_friendly.is_(jain_friendly))
    if max_price is not None:
        stmt = stmt.where(Dish.price <= max_price)
    if max_spice_level is not None:
        stmt = stmt.where(Dish.spice_level <= max_spice_level)

    dishes = list(db.scalars(stmt.limit(limit).offset(offset)).all())
    if exclude_allergens:
        blocked = normalize_allergens(exclude_allergens)
        dishes = [d for d in dishes if not (normalize_allergens(d.allergens) & blocked)]
    return dishes


def get_dish_or_404(db: Session, dish_id: str) -> Dish:
    dish = db.get(Dish, dish_id)
    if not dish:
        raise AppError(status_code=404, code="DISH_NOT_FOUND", message=f"Dish '{dish_id}' not found.")
    return dish
