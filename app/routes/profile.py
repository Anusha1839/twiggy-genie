"""User profile routes scoped strictly to the authenticated user."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import get_current_user
from app.database import get_db
from app.models import User, UserProfile
from app.schemas import ProfileResponse, ProfileUpsertRequest

router = APIRouter(prefix="/api/profile", tags=["profile"])


@router.get("", response_model=ProfileResponse)
def get_my_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfile:
    """Retrieve the authenticated user's profile."""
    profile = (
        db.query(UserProfile)
        .filter(UserProfile.user_id == current_user.id)
        .first()
    )
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Profile not found for current user",
        )
    return profile


@router.post("", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
def create_or_update_profile(
    payload: ProfileUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfile:
    """Create (or update if existing) the authenticated user's profile."""
    profile = (
        db.query(UserProfile)
        .filter(UserProfile.user_id == current_user.id)
        .first()
    )
    if profile is None:
        profile = UserProfile(
            user_id=current_user.id,
            address=payload.address.strip(),
            city=payload.city.strip(),
            diet=payload.diet,
            allergens=payload.allergens,
            default_budget=payload.default_budget,
        )
        db.add(profile)
    else:
        profile.address = payload.address.strip()
        profile.city = payload.city.strip()
        profile.diet = payload.diet
        profile.allergens = payload.allergens
        profile.default_budget = payload.default_budget

    db.commit()
    db.refresh(profile)
    return profile


@router.put("", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpsertRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserProfile:
    """Update the authenticated user's profile."""
    return create_or_update_profile(payload=payload, current_user=current_user, db=db)
