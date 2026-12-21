from typing import Literal
from pydantic import BaseModel, Field

DietType = Literal["veg", "nonveg", "jain", "eggetarian"]


class UserProfileSchema(BaseModel):
    """Pydantic schema for validating user dietary profiles."""

    name: str | None = None
    email: str | None = None
    city: str | None = None
    address: str | None = None
    diet: DietType | None = None
    allergens: list[str] = Field(default_factory=list)
    default_budget: float | None = Field(default=None, ge=0.0)
