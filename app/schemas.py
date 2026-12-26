"""Pydantic request and response schemas with input validation."""

import re
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

DIET_ALIASES = {
    "veg": "veg",
    "vegetarian": "veg",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non-vegetarian": "nonveg",
    "non_vegetarian": "nonveg",
    "non vegetarian": "nonveg",
    "jain": "jain",
}


def normalize_diet(value: str) -> str:
    """Validate and normalize diet preference to veg, jain, eggetarian, or nonveg."""
    if not isinstance(value, str):
        raise ValueError("diet must be a string")
    cleaned = value.strip().lower()
    if cleaned not in DIET_ALIASES:
        raise ValueError(
            "Invalid diet preference. Must be vegetarian (veg), jain, eggetarian, or non-vegetarian (nonveg)."
        )
    return DIET_ALIASES[cleaned]


def normalize_allergens(values: list[str]) -> list[str]:
    """Normalize allergen strings (lowercase, trimmed, deduplicated)."""
    seen: set[str] = set()
    result: list[str] = []
    for item in values:
        cleaned = item.strip().lower()
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=128)
    full_name: str = Field(default="", max_length=255)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Invalid email address")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return value.strip().lower()


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    is_active: bool
    is_eval: bool


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    email: str


class ProfileUpsertRequest(BaseModel):
    address: str = Field(default="", max_length=500)
    city: str = Field(default="", max_length=100)
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    default_budget: Optional[float] = Field(default=None, ge=0)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, value: str) -> str:
        return normalize_diet(value)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, value: list[str]) -> list[str]:
        return normalize_allergens(value)


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    address: str
    city: str
    diet: str
    allergens: list[str]
    default_budget: Optional[float] = None


class EvalTokenRequest(BaseModel):
    """Request body for POST /api/eval/token matching competition profile JSON."""

    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="", max_length=100)
    address: str = Field(default="", max_length=500)
    budget: Optional[float] = Field(default=None, ge=0)
    default_budget: Optional[float] = Field(default=None, ge=0)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, value: str) -> str:
        return normalize_diet(value)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, value: list[str]) -> list[str]:
        return normalize_allergens(value)


class EvalTokenResponse(BaseModel):
    token: str


# --- Stage 2 Commerce Schemas ---


class AddToCartRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=50)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class PreviewOrderRequest(BaseModel):
    delivery_address: Optional[str] = Field(default=None, max_length=500)


class HighValueConfirmRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1, max_length=64)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=1, max_length=64)
    high_value_confirmation_id: Optional[str] = Field(default=None, max_length=64)


class AdvanceOrderStatusRequest(BaseModel):
    target_status: Optional[str] = Field(default=None, max_length=30)


# --- Stage 3 Genie Agent Schemas ---


class GenieChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[str] = Field(default=None, max_length=64)


class GenieChatResponse(BaseModel):
    session_id: str
    reply: str
    tool_trace: list[dict] = Field(default_factory=list)
    cart: dict
    order_preview: Optional[dict] = None
    requires_confirmation: bool = False
    requires_high_value_confirmation: bool = False
    restaurants: Optional[list[dict]] = None
    menu: Optional[dict] = None
    usage: Optional[dict] = None
