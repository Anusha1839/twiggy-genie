"""Tests for dataset loading, validation, relationships, and idempotent seeding."""

from app.models import Dish, Restaurant
from app.services.dataset_loader import seed_database


def test_dataset_seeding_and_idempotency(db_session, client):
    first_summary = seed_database(db_session, "data/twiggy_genie_v1")
    assert first_summary["restaurants_inserted"] == 120
    assert first_summary["dishes_inserted"] == 3000
    assert first_summary["total_restaurants"] == 120
    assert first_summary["total_dishes"] == 3000

    # Re-running seed_database must be safe and insert 0 duplicates
    second_summary = seed_database(db_session, "data/twiggy_genie_v1")
    assert second_summary["restaurants_inserted"] == 0
    assert second_summary["dishes_inserted"] == 0
    assert second_summary["total_restaurants"] == 120
    assert second_summary["total_dishes"] == 3000

    # Verify specific official IDs and restaurant-dish relationship
    r001 = db_session.query(Restaurant).filter(Restaurant.id == "R001").first()
    assert r001 is not None
    assert r001.name == "Chaat Hub 1"
    assert len(r001.dishes) == 25

    d0001 = db_session.query(Dish).filter(Dish.id == "D0001").first()
    assert d0001 is not None
    assert d0001.restaurant_id == "R001"
    assert d0001.restaurant.id == "R001"

    # Verify health endpoint reflects seeded counts
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    health_data = health_resp.json()
    assert health_data["status"] == "ok"
    assert health_data["restaurants"] == 120
    assert health_data["dishes"] == 3000
