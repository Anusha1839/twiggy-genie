"""Competition evaluation endpoint for issuing a fresh user + bearer token."""

import secrets
import uuid

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth import create_access_token, hash_password
from app.database import get_db
from app.models import Cart, User, UserProfile
from app.schemas import EvalTokenRequest, EvalTokenResponse, ProfileResponse

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post(
    "/token",
    response_model=EvalTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_eval_token(
    payload: EvalTokenRequest,
    db: Session = Depends(get_db),
) -> EvalTokenResponse:
    """Create a fresh evaluation user with the submitted profile and return a bearer token."""
    unique_suffix = uuid.uuid4().hex[:12]
    eval_email = f"eval_{unique_suffix}@twiggy.local"
    random_password = secrets.token_urlsafe(24)

    user = User(
        email=eval_email,
        hashed_password=hash_password(random_password),
        full_name=f"Eval User {unique_suffix}",
        is_active=True,
        is_eval=True,
    )
    db.add(user)
    db.flush()

    budget_value = (
        payload.budget if payload.budget is not None else payload.default_budget
    )
    profile = UserProfile(
        user_id=user.id,
        address=payload.address.strip(),
        city=payload.city.strip(),
        diet=payload.diet,
        allergens=payload.allergens,
        default_budget=budget_value,
    )
    db.add(profile)
    db.add(Cart(user_id=user.id))

    db.commit()
    db.refresh(user)
    db.refresh(profile)

    token = create_access_token(user_id=user.id, email=user.email, is_eval=True)
    return EvalTokenResponse(
        access_token=token,
        token_type="bearer",
        user_id=user.id,
        email=user.email,
        profile=ProfileResponse.model_validate(profile),
    )
