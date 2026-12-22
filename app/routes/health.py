"""Health-check endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Dish, Restaurant

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)) -> dict:
    """Verify API and database connectivity and return dataset counts."""
    db.execute(text("SELECT 1"))
    restaurant_count = db.query(Restaurant).count()
    dish_count = db.query(Dish).count()
    return {
        "status": "ok",
        "database": "connected",
        "restaurants": restaurant_count,
        "dishes": dish_count,
    }
