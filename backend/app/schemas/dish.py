import re
from typing import Literal
from pydantic import BaseModel, Field, field_validator


class DishSourceSchema(BaseModel):
    """Pydantic schema for validating source dish records."""

    id: str
    restaurant_id: str
    name: str
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: int = Field(..., ge=0, le=5)
    allergens: list[str]
    price: float = Field(..., ge=0.0)
    prep_minutes: int = Field(..., ge=0)
    rating: float = Field(..., ge=0.0, le=5.0)

    @field_validator("id")
    @classmethod
    def validate_id_format(cls, value: str) -> str:
        if not re.fullmatch(r"D\d{4}", value):
            raise ValueError(f"Invalid dish id '{value}'; expected D0001-D3000 format.")
        return value

    @field_validator("restaurant_id")
    @classmethod
    def validate_restaurant_id(cls, value: str) -> str:
        if not re.fullmatch(r"R\d{3}", value):
            raise ValueError(f"Invalid restaurant_id '{value}'.")
        return value

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Dish name must be non-empty.")
        return value.strip()

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, value: list[str]) -> list[str]:
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            raise ValueError("Allergens must be a JSON array of strings.")
        return value
