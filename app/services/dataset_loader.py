"""Dataset loading, validation, and idempotent database seeding."""

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, init_db
from app.models import Dish, Restaurant

VALID_VEG_TYPES = {"veg", "egg", "nonveg"}


class RestaurantRecord(BaseModel):
    """Validated restaurant record from restaurants.json."""

    id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    city: str = Field(..., min_length=1)
    cuisine: str = Field(..., min_length=1)
    description: str = ""
    lat: float
    lng: float
    rating: float = Field(..., ge=0.0, le=5.0)
    open_hours: str = "10:00-23:00"
    is_open: bool = True
    price_band: int = Field(..., ge=1, le=4)

    @field_validator("description", mode="before")
    @classmethod
    def handle_missing_description(cls, value: Any) -> str:
        return "" if value is None else str(value)

    @field_validator("open_hours", mode="before")
    @classmethod
    def handle_missing_open_hours(cls, value: Any) -> str:
        return "10:00-23:00" if value is None or value == "" else str(value)

    @field_validator("is_open", mode="before")
    @classmethod
    def handle_missing_is_open(cls, value: Any) -> bool:
        return True if value is None else bool(value)


class DishRecord(BaseModel):
    """Validated dish record from dishes.json."""

    id: str = Field(..., min_length=1)
    restaurant_id: str = Field(..., min_length=1)
    name: str = Field(..., min_length=1)
    veg_type: str
    jain_friendly: bool = False
    spice_level: int = Field(..., ge=0, le=5)
    allergens: list[str] = Field(default_factory=list)
    price: float = Field(..., ge=0.0)
    prep_minutes: int = Field(..., ge=0)
    rating: float = Field(..., ge=0.0, le=5.0)

    @field_validator("veg_type")
    @classmethod
    def validate_veg_type(cls, value: str) -> str:
        if value not in VALID_VEG_TYPES:
            raise ValueError(f"Invalid veg_type '{value}'; expected one of {VALID_VEG_TYPES}")
        return value

    @field_validator("allergens", mode="before")
    @classmethod
    def handle_missing_allergens(cls, value: Any) -> list[str]:
        if value is None:
            return []
        if isinstance(value, str):
            # Support semicolon-separated string if ever loaded from CSV-like input
            return [a.strip() for a in value.split(";") if a.strip()]
        return [str(a).strip() for a in value if str(a).strip()]

    @field_validator("jain_friendly", mode="before")
    @classmethod
    def handle_missing_jain(cls, value: Any) -> bool:
        return False if value is None else bool(value)


def load_dataset_files(dataset_dir: str | Path) -> tuple[list[RestaurantRecord], list[DishRecord]]:
    """Read and validate restaurants.json and dishes.json from dataset_dir."""
    base_path = Path(dataset_dir)
    restaurants_path = base_path / "restaurants.json"
    dishes_path = base_path / "dishes.json"

    if not restaurants_path.exists():
        raise FileNotFoundError(f"Restaurants dataset file not found: {restaurants_path}")
    if not dishes_path.exists():
        raise FileNotFoundError(f"Dishes dataset file not found: {dishes_path}")

    with restaurants_path.open("r", encoding="utf-8") as f:
        raw_restaurants = json.load(f)
    with dishes_path.open("r", encoding="utf-8") as f:
        raw_dishes = json.load(f)

    restaurants = [RestaurantRecord.model_validate(item) for item in raw_restaurants]
    restaurant_ids = {r.id for r in restaurants}

    dishes: list[DishRecord] = []
    for item in raw_dishes:
        dish = DishRecord.model_validate(item)
        if dish.restaurant_id not in restaurant_ids:
            raise ValueError(
                f"Dish '{dish.id}' references unknown restaurant_id '{dish.restaurant_id}'"
            )
        dishes.append(dish)

    return restaurants, dishes


def seed_database(db: Session, dataset_dir: str | Path = settings.DATASET_DIR) -> dict[str, int]:
    """Idempotently seed restaurants and dishes into the database."""
    restaurants, dishes = load_dataset_files(dataset_dir)

    existing_restaurant_ids = {row[0] for row in db.query(Restaurant.id).all()}
    existing_dish_ids = {row[0] for row in db.query(Dish.id).all()}

    new_restaurants = [
        Restaurant(**r.model_dump())
        for r in restaurants
        if r.id not in existing_restaurant_ids
    ]
    new_dishes = [
        Dish(**d.model_dump())
        for d in dishes
        if d.id not in existing_dish_ids
    ]

    if new_restaurants:
        db.add_all(new_restaurants)
        db.flush()
    if new_dishes:
        db.add_all(new_dishes)

    db.commit()

    return {
        "restaurants_inserted": len(new_restaurants),
        "dishes_inserted": len(new_dishes),
        "total_restaurants": db.query(Restaurant).count(),
        "total_dishes": db.query(Dish).count(),
    }


if __name__ == "__main__":
    init_db()
    session = SessionLocal()
    try:
        summary = seed_database(session, settings.DATASET_DIR)
        print(f"Database seeding complete: {summary}")
    finally:
        session.close()
