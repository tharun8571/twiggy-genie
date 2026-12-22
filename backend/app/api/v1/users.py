from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.api.v1.auth import _serialize_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.user import DietType

router = APIRouter(prefix="/users", tags=["users"])


class UpdateProfileRequest(BaseModel):
    name: str | None = None
    city: str | None = None
    address: str | None = None
    diet: DietType | None = None
    allergens: list[str] | None = None
    default_budget: float | None = Field(default=None, ge=0.0)


@router.get("/me")
def get_profile(current_user: User = Depends(get_current_user)) -> dict:
    return _serialize_user(current_user)


@router.patch("/me")
def update_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(current_user, field, value)
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user)
