from fastapi import APIRouter, Depends
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session

from app.api.dependencies import get_bearer_token, get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.user import DietType
from app.services.auth_service import login_user, logout_user, refresh_user_session, register_user, send_password_reset, update_user_password

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str = Field(..., min_length=6)
    city: str | None = None
    address: str | None = None
    diet: DietType | None = None
    allergens: list[str] = Field(default_factory=list)
    default_budget: float | None = Field(default=None, ge=0.0)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ResetPasswordRequest(BaseModel):
    email: EmailStr


class RefreshRequest(BaseModel):
    refresh_token: str


class UpdatePasswordRequest(BaseModel):
    access_token: str | None = None
    token_hash: str | None = None
    new_password: str = Field(..., min_length=6)


def _serialize_user(user: User) -> dict:
    return {
        "id": str(user.id),
        "name": user.name,
        "email": user.email,
        "city": user.city,
        "address": user.address,
        "diet": user.diet,
        "allergens": user.allergens or [],
        "default_budget": float(user.default_budget) if user.default_budget is not None else None,
    }


@router.post("/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> dict:
    result = register_user(db, **payload.model_dump())
    result["user"] = _serialize_user(result["user"])
    return result


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict:
    result = login_user(db, email=payload.email, password=payload.password)
    result["user"] = _serialize_user(result["user"])
    return result


@router.post("/logout")
def logout(token: str = Depends(get_bearer_token)) -> dict:
    return logout_user(token)


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest) -> dict:
    return send_password_reset(payload.email)


@router.post("/refresh")
def refresh(payload: RefreshRequest) -> dict:
    return refresh_user_session(payload.refresh_token)


@router.post("/update-password")
def update_password(payload: UpdatePasswordRequest) -> dict:
    return update_user_password(
        access_token=payload.access_token,
        token_hash=payload.token_hash,
        new_password=payload.new_password,
    )


@router.get("/me")
def get_me(current_user: User = Depends(get_current_user)) -> dict:
    return _serialize_user(current_user)
