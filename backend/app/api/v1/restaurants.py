from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.services.restaurant_service import get_restaurant_or_404, list_dishes, list_restaurants

router = APIRouter(prefix="/restaurants", tags=["restaurants"])


def _serialize_restaurant(r: Restaurant) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        "description": r.description,
        "latitude": r.latitude,
        "longitude": r.longitude,
        "rating": float(r.rating) if r.rating is not None else None,
        "open_hours": r.open_hours,
        "is_open": r.is_open,
        "price_band": r.price_band,
    }


def _serialize_dish(d: Dish) -> dict:
    return {
        "id": d.id,
        "restaurant_id": d.restaurant_id,
        "name": d.name,
        "veg_type": d.veg_type,
        "jain_friendly": d.jain_friendly,
        "spice_level": d.spice_level,
        "allergens": d.allergens or [],
        "price": float(d.price),
        "prep_minutes": d.prep_minutes,
        "rating": float(d.rating) if d.rating is not None else None,
    }


@router.get("")
def get_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    max_price_band: int | None = Query(default=None, ge=1, le=4),
    open_only: bool = False,
    veg_only: bool = False,
    sort_by: str = Query(default="rating", pattern="^(rating|price_band)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=20, ge=1, le=120),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = list_restaurants(
        db,
        city=city,
        cuisine=cuisine,
        min_rating=min_rating,
        max_price_band=max_price_band,
        open_only=open_only,
        veg_only=veg_only,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )
    return [_serialize_restaurant(r) for r in rows]


@router.get("/search")
def search_restaurants(
    q: str = Query(..., min_length=1),
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    max_price_band: int | None = Query(default=None, ge=1, le=4),
    open_only: bool = False,
    veg_only: bool = False,
    sort_by: str = Query(default="rating", pattern="^(rating|price_band)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    limit: int = Query(default=20, ge=1, le=120),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = list_restaurants(
        db,
        city=city,
        cuisine=cuisine,
        min_rating=min_rating,
        max_price_band=max_price_band,
        open_only=open_only,
        veg_only=veg_only,
        q=q,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )
    return [_serialize_restaurant(r) for r in rows]


@router.get("/{restaurant_id}")
def get_restaurant(restaurant_id: str, db: Session = Depends(get_db)) -> dict:
    return _serialize_restaurant(get_restaurant_or_404(db, restaurant_id))


@router.get("/{restaurant_id}/menu")
def get_restaurant_menu(
    restaurant_id: str,
    q: str | None = None,
    veg_type: str | None = Query(default=None, pattern="^(veg|egg|nonveg)$"),
    jain_friendly: bool | None = None,
    max_price: float | None = Query(default=None, ge=0.0),
    exclude_allergens: list[str] | None = Query(default=None),
    max_spice_level: int | None = Query(default=None, ge=0, le=5),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[dict]:
    get_restaurant_or_404(db, restaurant_id)
    dishes = list_dishes(
        db,
        restaurant_id=restaurant_id,
        q=q,
        veg_type=veg_type,
        jain_friendly=jain_friendly,
        max_price=max_price,
        exclude_allergens=exclude_allergens,
        max_spice_level=max_spice_level,
        limit=limit,
        offset=offset,
    )
    return [_serialize_dish(d) for d in dishes]
