"""Tests for Commerce API: search, menu, cart, confirmation safety, and order lifecycle."""

from datetime import datetime, timedelta, timezone

from app.models import Dish, OrderConfirmation, Restaurant


def _seed_sample_commerce_data(db_session):
    open_rest = Restaurant(
        id="R001",
        name="Chaat Hub 1",
        city="Bengaluru",
        cuisine="South Indian",
        description="Fresh South Indian food.",
        lat=13.04221,
        lng=77.61355,
        rating=4.7,
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    closed_rest = Restaurant(
        id="R002",
        name="Closed Kitchen",
        city="Bengaluru",
        cuisine="North Indian",
        description="Closed right now.",
        lat=12.97,
        lng=77.59,
        rating=4.2,
        open_hours="10:00-23:00",
        is_open=False,
        price_band=2,
    )
    db_session.add_all([open_rest, closed_rest])
    db_session.flush()

    dishes = [
        Dish(
            id="D0001",
            restaurant_id="R001",
            name="Mysore Masala Dosa",
            veg_type="veg",
            jain_friendly=False,
            spice_level=4,
            allergens=[],
            price=220,
            prep_minutes=10,
            rating=4.5,
        ),
        Dish(
            id="D0002",
            restaurant_id="R001",
            name="Jain Rava Upma",
            veg_type="veg",
            jain_friendly=True,
            spice_level=1,
            allergens=["gluten"],
            price=150,
            prep_minutes=12,
            rating=4.6,
        ),
        Dish(
            id="D0003",
            restaurant_id="R001",
            name="Chettinad Chicken",
            veg_type="nonveg",
            jain_friendly=False,
            spice_level=4,
            allergens=[],
            price=320,
            prep_minutes=18,
            rating=4.1,
        ),
        Dish(
            id="D0004",
            restaurant_id="R002",
            name="Closed Paneer",
            veg_type="veg",
            jain_friendly=True,
            spice_level=2,
            allergens=["dairy"],
            price=200,
            prep_minutes=15,
            rating=4.0,
        ),
    ]
    db_session.add_all(dishes)
    db_session.commit()


def _get_auth_headers(client, email: str = "buyer@example.com") -> dict[str, str]:
    resp = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123"},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_restaurant_search_and_menu_filters(client, db_session):
    _seed_sample_commerce_data(db_session)
    headers = _get_auth_headers(client)

    # Search open South Indian jain-friendly restaurants under 200
    resp = client.get(
        "/api/restaurants",
        params={"cuisine": "South", "jain_only": True, "max_price": 200, "city": "Bengaluru"},
        headers=headers,
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["restaurants"][0]["id"] == "R001"
    assert data["restaurants"][0]["estimated_eta_minutes"] > 0

    # Menu excludes gluten allergen
    menu_resp = client.get(
        "/api/restaurants/R001/menu",
        params={"veg_only": True, "exclude_allergens": ["gluten"]},
        headers=headers,
    )
    assert menu_resp.status_code == 200
    dishes = menu_resp.json()["dishes"]
    assert [d["id"] for d in dishes] == ["D0001"]


def test_cart_operations_and_closed_restaurant_rejected(client, db_session):
    _seed_sample_commerce_data(db_session)
    headers = _get_auth_headers(client)

    # Closed restaurant dish rejected
    closed_resp = client.post(
        "/api/cart/items",
        json={"dish_id": "D0004", "quantity": 1},
        headers=headers,
    )
    assert closed_resp.status_code == 400

    # Add valid dish
    add_resp = client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 2},
        headers=headers,
    )
    assert add_resp.status_code == 201
    assert add_resp.json()["subtotal"] == 440.0

    # Update quantity
    upd_resp = client.put(
        "/api/cart/items/D0001",
        json={"quantity": 3},
        headers=headers,
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["total"] == 660.0

    # Remove dish
    del_resp = client.delete("/api/cart/items/D0001", headers=headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["items"] == []


def test_order_confirmation_safety_and_lifecycle(client, db_session):
    _seed_sample_commerce_data(db_session)
    headers_a = _get_auth_headers(client, "usera@example.com")
    headers_b = _get_auth_headers(client, "userb@example.com")

    # Add dish for User A
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers_a)

    # Invalid confirmation ID rejected
    bad_place = client.post("/api/orders", json={"confirmation_id": "conf_fake"}, headers=headers_a)
    assert bad_place.status_code == 404

    # Preview generates confirmation ID
    prev1 = client.post("/api/orders/preview", json={}, headers=headers_a)
    assert prev1.status_code == 200
    conf_id = prev1.json()["confirmation_id"]

    # User B cannot use User A's confirmation ID
    cross_user = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=headers_b)
    assert cross_user.status_code == 403

    # Changing cart invalidates confirmation ID
    client.post("/api/cart/items", json={"dish_id": "D0002", "quantity": 1}, headers=headers_a)
    stale_place = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=headers_a)
    assert stale_place.status_code == 409

    # Expired confirmation ID rejected
    prev2 = client.post("/api/orders/preview", json={}, headers=headers_a)
    conf2_id = prev2.json()["confirmation_id"]
    conf_row = db_session.query(OrderConfirmation).filter(OrderConfirmation.id == conf2_id).first()
    conf_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    expired_place = client.post("/api/orders", json={"confirmation_id": conf2_id}, headers=headers_a)
    assert expired_place.status_code == 400

    # Fresh preview -> valid placement
    prev3 = client.post(
        "/api/orders/preview",
        json={"delivery_address": "42 Indiranagar, Bengaluru"},
        headers=headers_a,
    )
    conf3_id = prev3.json()["confirmation_id"]
    order_resp = client.post("/api/orders", json={"confirmation_id": conf3_id}, headers=headers_a)
    assert order_resp.status_code == 201
    order = order_resp.json()
    order_id = order["order_id"]
    assert order["status"] == "PLACED"
    assert order["total_amount"] == 370.0  # 220 + 150

    # Duplicate placement with same confirmation ID rejected
    dup_resp = client.post("/api/orders", json={"confirmation_id": conf3_id}, headers=headers_a)
    assert dup_resp.status_code == 409

    # User B cannot track or cancel User A's order
    assert client.get(f"/api/orders/{order_id}", headers=headers_b).status_code == 403
    assert client.post(f"/api/orders/{order_id}/cancel", headers=headers_b).status_code == 403

    # Invalid transition rejected (PLACED -> DELIVERED)
    bad_adv = client.post(
        f"/api/orders/{order_id}/advance",
        json={"target_status": "DELIVERED"},
        headers=headers_a,
    )
    assert bad_adv.status_code == 400

    # Valid lifecycle: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    for expected in ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]:
        adv = client.post(f"/api/orders/{order_id}/advance", json={}, headers=headers_a)
        assert adv.status_code == 200
        assert adv.json()["status"] == expected

    # Cannot cancel once DELIVERED
    late_cancel = client.post(f"/api/orders/{order_id}/cancel", headers=headers_a)
    assert late_cancel.status_code == 400
