import re
from typing import Any
from pydantic import BaseModel, Field, field_validator


class RestaurantSourceSchema(BaseModel):
    """Pydantic schema for validating source restaurant records."""

    id: str
    name: str
    city: str
    cuisine: str | None = None
    description: str | None = None
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)
    rating: float = Field(..., ge=0.0, le=5.0)
    open_hours: Any = None
    is_open: bool
    price_band: int = Field(..., ge=1, le=4)

    @field_validator("id")
    @classmethod
    def validate_id_format(cls, value: str) -> str:
        if not re.fullmatch(r"R\d{3}", value):
            raise ValueError(f"Invalid restaurant id '{value}'; expected R001-R120 format.")
        return value

    @field_validator("name", "city")
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Field must be non-empty.")
        return value.strip()
