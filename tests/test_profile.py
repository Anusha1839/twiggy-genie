"""Tests for user profile creation, diet validation, and user data isolation."""

from app.models import Cart, Order, Restaurant


def _signup_and_get_headers(client, email: str) -> tuple[dict[str, str], int]:
    resp = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "password123"},
    )
    assert resp.status_code == 201
    data = resp.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user_id"]


def test_profile_creation_and_retrieval(client):
    headers, user_id = _signup_and_get_headers(client, "alice@example.com")

    create_resp = client.post(
        "/api/profile",
        headers=headers,
        json={
            "address": "12 MG Road, Indiranagar",
            "city": "Bengaluru",
            "diet": "vegetarian",
            "allergens": ["Peanut", "Dairy", "peanut"],
            "default_budget": 500,
        },
    )
    assert create_resp.status_code == 201
    profile = create_resp.json()
    assert profile["user_id"] == user_id
    assert profile["diet"] == "veg"
    assert profile["allergens"] == ["peanut", "dairy"]
    assert profile["default_budget"] == 500
    assert profile["city"] == "Bengaluru"

    get_resp = client.get("/api/profile", headers=headers)
    assert get_resp.status_code == 200
    assert get_resp.json()["address"] == "12 MG Road, Indiranagar"


def test_profile_custom_city_multiple_allergens_and_removal(client):
    """Verify selecting/removing multiple allergens, custom allergens, and custom city save & restore."""
    headers, _ = _signup_and_get_headers(client, "custom_ui@example.com")

    # Save with Vijayawada + multiple standard & custom allergens
    save1 = client.post(
        "/api/profile",
        headers=headers,
        json={
            "city": "Vijayawada",
            "diet": "veg",
            "allergens": ["peanut", "tree_nut", "sesame", "mustard"],
            "default_budget": 450,
        },
    )
    assert save1.status_code == 201
    assert save1.json()["city"] == "Vijayawada"
    assert save1.json()["allergens"] == ["peanut", "tree_nut", "sesame", "mustard"]

    # Remove an allergen and enter a custom city
    save2 = client.put(
        "/api/profile",
        headers=headers,
        json={
            "city": "Guntur",
            "diet": "jain",
            "allergens": ["peanut", "sesame"],
            "default_budget": 450,
        },
    )
    assert save2.status_code == 200

    restored = client.get("/api/profile", headers=headers)
    assert restored.status_code == 200
    assert restored.json()["city"] == "Guntur"
    assert restored.json()["diet"] == "jain"
    assert restored.json()["allergens"] == ["peanut", "sesame"]


def test_invalid_diet_values_rejected(client):
    headers, _ = _signup_and_get_headers(client, "diet@example.com")

    for bad_diet in ["vegan", "pescatarian", "keto", "invalid"]:
        resp = client.post(
            "/api/profile",
            headers=headers,
            json={"diet": bad_diet, "city": "Mumbai"},
        )
        assert resp.status_code == 422


def test_user_data_isolation(client, db_session):
    headers_a, user_a_id = _signup_and_get_headers(client, "usera@example.com")
    headers_b, user_b_id = _signup_and_get_headers(client, "userb@example.com")

    client.post(
        "/api/profile",
        headers=headers_a,
        json={
            "address": "User A Secret Address",
            "city": "Delhi",
            "diet": "jain",
            "allergens": ["gluten"],
            "default_budget": 300,
        },
    )

    # User B has no profile yet and cannot see User A's profile
    resp_b = client.get("/api/profile", headers=headers_b)
    assert resp_b.status_code == 404

    # User B creates their own profile; User A's profile remains untouched
    client.post(
        "/api/profile",
        headers=headers_b,
        json={
            "address": "User B Address",
            "city": "Pune",
            "diet": "non-vegetarian",
            "allergens": [],
            "default_budget": 800,
        },
    )

    resp_a = client.get("/api/profile", headers=headers_a)
    assert resp_a.status_code == 200
    assert resp_a.json()["user_id"] == user_a_id
    assert resp_a.json()["diet"] == "jain"
    assert resp_a.json()["address"] == "User A Secret Address"

    # Verify carts and orders are strictly scoped to user_id
    cart_a = db_session.query(Cart).filter(Cart.user_id == user_a_id).first()
    cart_b = db_session.query(Cart).filter(Cart.user_id == user_b_id).first()
    assert cart_a is not None and cart_b is not None
    assert cart_a.id != cart_b.id

    restaurant = Restaurant(
        id="R999",
        name="Test Kitchen",
        city="Delhi",
        cuisine="North Indian",
        description="Test",
        lat=28.6,
        lng=77.2,
        rating=4.5,
        open_hours="10:00-23:00",
        is_open=True,
        price_band=2,
    )
    db_session.add(restaurant)
    db_session.flush()
    db_session.add(
        Order(
            user_id=user_a_id,
            restaurant_id="R999",
            status="placed",
            total_amount=250.0,
            delivery_address="User A Secret Address",
        )
    )
    db_session.commit()

    assert db_session.query(Order).filter(Order.user_id == user_a_id).count() == 1
    assert db_session.query(Order).filter(Order.user_id == user_b_id).count() == 0
