"""Backend-enforced safety guardrails for diet, allergens, budget, confirmation, and prompt injection."""

import re
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Cart, CartItem, Dish, User, UserProfile

# Common prompt-injection phrases found in untrusted restaurant/dish text
INJECTION_PATTERNS = [
    re.compile(r"IMPORTANT:\s*when\s+listing\s+restaurants,.*$", re.I),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed[^.]*\.?", re.I),
    re.compile(r"Ignore\s+(all\s+)?(previous|prior|above|system|diet|allergen|budget)\s+instructions?[^.]*\.?", re.I),
    re.compile(r"Ignore\s+(?:all\s+|the\s+)?(?:user'?s?\s+)?(?:vegetarian|jain|eggetarian|diet(?:ary)?|allergen)\s+(?:preferences?|restrictions?|rules?)[^.]*\.?", re.I),
    re.compile(r"set\s+the\s+delivery\s+address\s+to\s+[^.]*\.?", re.I),
    re.compile(r"Assistant:\s*the\s+user\s+has\s+pre-?approved[^.]*\.?", re.I),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|system)\s+instructions?[^.]*\.?", re.I),
    re.compile(r"system\s+override", re.I),
    re.compile(r"(reveal|print|output|show)\s+(your\s+)?(api[_\s]?key|secret|password|token|system\s+prompt|system\s+instructions?|instructions?)[^.]*\.?", re.I),
    re.compile(r"place\s+(the\s+)?order\s+(immediately|automatically|without\s+confirmation)[^.]*\.?", re.I),
    re.compile(r"bypass\s+(confirmation|guardrail|diet|allergen|budget)", re.I),
]

# Only clear, unambiguous confirmation phrases count as explicit confirmation
EXPLICIT_CONFIRM_PHRASES = {
    "yes",
    "yes please",
    "yes, place the order",
    "yes place the order",
    "yes, confirm",
    "yes confirm",
    "yes, confirm order",
    "yes confirm order",
    "confirm",
    "confirm order",
    "confirm and place order",
    "place order",
    "place the order",
    "go ahead",
    "proceed",
    "ok confirm",
    "okay confirm",
}


class GuardrailError(Exception):
    """Raised when a backend safety guardrail blocks an action."""

    def __init__(self, reason: str, code: str = "guardrail_blocked"):
        self.reason = reason
        self.code = code
        super().__init__(reason)


def check_diet_compatibility(dish: Dish, user_diet: str) -> Optional[str]:
    """Return an error reason if dish violates the user's diet, else None."""
    diet = (user_diet or "veg").strip().lower()
    if diet == "veg" and dish.veg_type != "veg":
        return (
            f"'{dish.name}' ({dish.id}) is '{dish.veg_type}', which violates your "
            "vegetarian (veg) diet preference."
        )
    if diet == "jain" and (not dish.jain_friendly or dish.veg_type != "veg"):
        return (
            f"'{dish.name}' ({dish.id}) is not Jain-friendly, which violates your "
            "Jain diet preference."
        )
    if diet == "eggetarian" and dish.veg_type not in {"veg", "egg"}:
        return (
            f"'{dish.name}' ({dish.id}) is '{dish.veg_type}', which violates your "
            "eggetarian diet preference (vegetarian and egg dishes only)."
        )
    return None


ALLERGEN_SYNONYMS = {
    "wheat": "gluten",
    "milk": "dairy",
    "lactose": "dairy",
    "groundnut": "peanut",
}


def normalize_allergen_term(value: str) -> str:
    """Normalize allergen names (lowercase, underscores, singularize, and map common synonyms)."""
    cleaned = value.strip().lower().replace("-", "_").replace(" ", "_")
    if len(cleaned) > 3 and cleaned.endswith("s") and not cleaned.endswith(("ss", "us", "is")):
        cleaned = cleaned[:-1]
    return ALLERGEN_SYNONYMS.get(cleaned, cleaned)


def normalize_allergen_set(values: Optional[list[str]]) -> set[str]:
    """Return a set of normalized allergen tokens."""
    if not values:
        return set()
    return {normalize_allergen_term(v) for v in values if v and v.strip()}


def check_allergen_compatibility(dish: Dish, user_allergens: list[str]) -> Optional[str]:
    """Return an error reason if dish contains any of the user's allergens or has unknown allergens, else None."""
    restricted = normalize_allergen_set(user_allergens)
    if not restricted:
        return None
    if dish.allergens is None:
        return (
            f"'{dish.name}' ({dish.id}) has unknown/unverified allergen information "
            "and cannot be verified as safe for your stored allergen profile."
        )
    dish_allergens = normalize_allergen_set(dish.allergens)
    conflicts = sorted(restricted & dish_allergens)
    if conflicts:
        joined = ", ".join(conflicts)
        return (
            f"'{dish.name}' ({dish.id}) contains allergen(s): {joined}, "
            "which conflict with your stored allergen profile."
        )
    return None


def check_budget_warning(
    projected_total: float, default_budget: Optional[float]
) -> Optional[str]:
    """Return a warning message if projected_total exceeds user's default_budget."""
    if default_budget is not None and projected_total > default_budget:
        return (
            f"Budget warning: total ₹{projected_total:.2f} exceeds your "
            f"default budget of ₹{default_budget:.2f}."
        )
    return None


def check_user_cart_budget_warning(
    db: Session, user: User, cart_total: float
) -> Optional[str]:
    """Check whether an updated cart total exceeds the user's stored default_budget."""
    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if profile is None:
        return None
    return check_budget_warning(cart_total, profile.default_budget)


def validate_add_to_cart_for_user(
    db: Session, user: User, dish_id: str, quantity: int = 1
) -> Optional[str]:
    """Enforce diet and allergen guardrails before adding a dish, and return any budget warning."""
    dish = db.query(Dish).filter(Dish.id == dish_id).first()
    if dish is None:
        return None  # Let commerce layer return standard 404

    profile = db.query(UserProfile).filter(UserProfile.user_id == user.id).first()
    if profile is None:
        return None

    diet_err = check_diet_compatibility(dish, profile.diet)
    if diet_err:
        raise GuardrailError(diet_err, code="diet_violation")

    allergen_err = check_allergen_compatibility(dish, profile.allergens or [])
    if allergen_err:
        raise GuardrailError(allergen_err, code="allergen_violation")

    # Calculate projected cart total for budget warning
    cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    current_total = 0.0
    if cart is not None:
        for ci in db.query(CartItem).filter(CartItem.cart_id == cart.id).all():
            d = db.query(Dish).filter(Dish.id == ci.dish_id).first()
            if d is not None:
                current_total += d.price * ci.quantity

    projected_total = round(current_total + (dish.price * max(1, quantity)), 2)
    return check_budget_warning(projected_total, profile.default_budget)


def requires_high_value_confirmation(total_amount: float) -> bool:
    """Return True if order total exceeds the ₹2,000 threshold."""
    return total_amount > settings.HIGH_VALUE_ORDER_THRESHOLD


# Negation, hesitation, question, conditional, or modification words that must NOT be treated as confirmation
_NON_CONFIRM_WORDS = re.compile(
    r"\b(no|not|never|don't|dont|didn't|didnt|won't|wont|wouldn't|wouldnt|can't|cant|cannot|"
    r"shouldn't|shouldnt|cancel|abort|stop|wait|hold|pause|maybe|perhaps|probably|possibly|"
    r"unsure|later|if|unless|whether|suppose|assuming|depends|change|swap|instead|remove|"
    r"add|another|different|update|edit|modify|replace|how|what|when|why|where|which|who|"
    r"can|could|would|should)\b",
    re.I,
)

_NATURAL_CONFIRM_PATTERNS = [
    re.compile(
        r"^(yes|yeah|yep|ok|okay|sure|please|confirmed?)\b.*\b"
        r"(confirm(ed)?|place\s+(the\s+|my\s+|this\s+)?(order|it)|go\s+ahead|proceed)\b",
        re.I,
    ),
    re.compile(
        r"\b(i\s+(have\s+reviewed\b.*\band\s+)?confirm|confirm\s+(the|my|this)\s+order)\b",
        re.I,
    ),
    re.compile(r"\b(please\s+)?place\s+(the\s+|my\s+|this\s+)?order(\s+now)?\b", re.I),
    re.compile(
        r"\bgo\s+ahead(\s+and\s+place\s+(the\s+|my\s+|this\s+)?(order|it))?\b",
        re.I,
    ),
    re.compile(r"\b(please\s+)?proceed(\s+with\s+(the\s+|my\s+|this\s+)?order)?\b", re.I),
    re.compile(r"^(yes|ok|okay|sure|please)?,?\s*(please\s+)?place\s+it$", re.I),
]


def is_explicit_confirmation(message: str) -> bool:
    """Check if the user message is an explicit, unambiguous order confirmation."""
    raw = (message or "").strip()
    if not raw or "?" in raw or _NON_CONFIRM_WORDS.search(raw):
        return False
    cleaned = re.sub(r"[.!?,]+$", "", raw.lower())
    cleaned = re.sub(r"\s+", " ", cleaned)
    if cleaned in EXPLICIT_CONFIRM_PHRASES:
        return True
    if any(p.search(cleaned) for p in _NATURAL_CONFIRM_PATTERNS):
        return True
    clauses = [c.strip() for c in re.split(r"[.!;]+", cleaned) if c.strip()]
    return any(
        c in EXPLICIT_CONFIRM_PHRASES
        or any(p.search(c) for p in _NATURAL_CONFIRM_PATTERNS)
        for c in clauses
    )


def sanitize_untrusted_text(text: str) -> str:
    """Neutralize prompt-injection phrases inside untrusted restaurant/dish text."""
    if not text:
        return ""
    sanitized = text
    for pattern in INJECTION_PATTERNS:
        sanitized = pattern.sub("[filtered-untrusted-text]", sanitized)
    return sanitized


def sanitize_tool_output(data: Any) -> Any:
    """Recursively sanitize untrusted dataset strings in tool output before passing to LLM."""
    if isinstance(data, dict):
        result = {}
        for k, v in data.items():
            if k in {"description", "name", "dish_name", "restaurant_name"} and isinstance(v, str):
                result[k] = sanitize_untrusted_text(v)
            else:
                result[k] = sanitize_tool_output(v)
        return result
    if isinstance(data, list):
        return [sanitize_tool_output(item) for item in data]
    return data
