from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.restaurants import _serialize_dish
from app.core.database import get_db
from app.services.restaurant_service import get_dish_or_404, list_dishes

router = APIRouter(prefix="/dishes", tags=["dishes"])


@router.get("")
def get_dishes(
    restaurant_id: str | None = None,
    city: str | None = None,
    q: str | None = None,
    veg_type: str | None = Query(default=None, pattern="^(veg|egg|nonveg)$"),
    jain_friendly: bool | None = None,
    max_price: float | None = Query(default=None, ge=0.0),
    exclude_allergens: list[str] | None = Query(default=None),
    max_spice_level: int | None = Query(default=None, ge=0, le=5),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> list[dict]:
    dishes = list_dishes(
        db,
        restaurant_id=restaurant_id,
        city=city,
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


@router.get("/{dish_id}")
def get_dish(dish_id: str, db: Session = Depends(get_db)) -> dict:
    return _serialize_dish(get_dish_or_404(db, dish_id))
