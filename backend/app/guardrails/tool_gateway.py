from typing import Any, Literal
from pydantic import BaseModel, Field, ValidationError

from app.core.exceptions import AppError

DecisionType = Literal["ALLOW", "BLOCK", "CLARIFY", "REQUIRE_CONFIRMATION"]
RiskType = Literal["LOW", "MEDIUM", "HIGH"]

TOOL_RISK_MAP: dict[str, RiskType] = {
    "search_restaurants": "LOW",
    "get_menu": "LOW",
    "view_cart": "LOW",
    "track_order": "LOW",
    "get_order_timeline": "LOW",
    "get_weather": "LOW",
    "add_to_cart": "MEDIUM",
    "clear_cart": "MEDIUM",
    "preview_order": "MEDIUM",
    "place_order": "HIGH",
    "cancel_order": "HIGH",
}

ALLOWED_TOOLS = frozenset(TOOL_RISK_MAP.keys())


class PreToolDecision(BaseModel):
    decision: DecisionType
    tool_name: str
    risk: RiskType
    reason: str
    validated_args: dict[str, Any] = Field(default_factory=dict)


class _AddToCartArgs(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=32)
    quantity: int = Field(..., ge=1, le=50)


class _PlaceOrderArgs(BaseModel):
    confirmation_id: str = Field(..., min_length=32, max_length=64)
    delivery_address: str | None = Field(default=None, max_length=500)
    high_value_approved: bool = False


class _ClearCartArgs(BaseModel):
    confirmed: bool = False


class _GetWeatherArgs(BaseModel):
    location: str | None = Field(default=None, max_length=100)


def evaluate_tool_call(tool_name: str, args: dict[str, Any]) -> PreToolDecision:
    """Deterministic (<1ms) pre-tool execution security check."""
    if tool_name not in ALLOWED_TOOLS:
        return PreToolDecision(
            decision="BLOCK",
            tool_name=tool_name,
            risk="HIGH",
            reason=f"Tool '{tool_name}' is not in the approved allowlist.",
        )

    risk = TOOL_RISK_MAP[tool_name]
    try:
        if tool_name == "add_to_cart":
            validated = _AddToCartArgs.model_validate(args).model_dump()
        elif tool_name == "place_order":
            validated = _PlaceOrderArgs.model_validate(args).model_dump()
        elif tool_name == "get_weather":
            validated = _GetWeatherArgs.model_validate(args).model_dump()
        elif tool_name == "clear_cart":
            validated = _ClearCartArgs.model_validate(args).model_dump()
            if not validated["confirmed"]:
                return PreToolDecision(
                    decision="BLOCK",
                    tool_name=tool_name,
                    risk=risk,
                    reason="Explicit user permission (confirmed=true) is required to clear the cart.",
                )
        else:
            validated = args
    except ValidationError as exc:
        return PreToolDecision(
            decision="BLOCK",
            tool_name=tool_name,
            risk=risk,
            reason=f"Invalid tool arguments: {exc.errors()[0].get('msg', 'validation failed')}",
        )

    return PreToolDecision(
        decision="ALLOW",
        tool_name=tool_name,
        risk=risk,
        reason="All pre-execution checks passed.",
        validated_args=validated,
    )


def validate_tool_call(tool_name: str, args: dict[str, Any]) -> dict[str, Any]:
    """Validate tool name and arguments, raising AppError if blocked."""
    result = evaluate_tool_call(tool_name, args)
    if result.decision != "ALLOW":
        status_code = 403 if tool_name not in ALLOWED_TOOLS else 422
        code = "UNAUTHORIZED_TOOL" if tool_name not in ALLOWED_TOOLS else "INVALID_TOOL_ARGUMENTS"
        raise AppError(status_code=status_code, code=code, message=result.reason)
    return result.validated_args
