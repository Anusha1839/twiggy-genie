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


def test_peanut_allergy_rejected_in_commerce_service_and_rest_cart(client, db_session):
    """Verify direct commerce.add_to_cart and REST POST /api/cart/items block peanut dishes without modifying cart."""
    import pytest
    from app.models import User, UserProfile
    from app.services import commerce

    _seed_sample_commerce_data(db_session)
    # Add a peanut-containing dish to R001
    peanut_dish = Dish(
        id="D0010",
        restaurant_id="R001",
        name="Lemon Rice (Regular)",
        veg_type="veg",
        jain_friendly=False,
        spice_level=2,
        allergens=["peanut"],
        price=180,
        prep_minutes=12,
        rating=4.3,
    )
    db_session.add(peanut_dish)
    db_session.commit()

    headers = _get_auth_headers(client, "peanut_rest@example.com")
    # Save profile with plural 'peanuts'
    prof_resp = client.post(
        "/api/profile",
        headers=headers,
        json={"diet": "veg", "allergens": ["peanuts"], "city": "Bengaluru"},
    )
    assert prof_resp.status_code == 201
    user = db_session.query(User).filter(User.email == "peanut_rest@example.com").first()

    # 1. Direct commerce service call rejects peanut dish and leaves cart empty
    with pytest.raises(commerce.CommerceError) as exc_info:
        commerce.add_to_cart(db_session, user, "D0010", quantity=1)
    assert exc_info.value.status_code == 400
    assert "peanut" in exc_info.value.detail.lower()
    assert commerce.view_cart(db_session, user)["items"] == []

    # 2. REST POST /api/cart/items rejects peanut dish and leaves cart empty
    bad_resp = client.post(
        "/api/cart/items",
        json={"dish_id": "D0010", "quantity": 1},
        headers=headers,
    )
    assert bad_resp.status_code == 400
    assert "peanut" in bad_resp.json()["detail"].lower()
    assert client.get("/api/cart", headers=headers).json()["items"] == []

    # 3. Safe dish (D0001, allergens=[]) succeeds
    ok_resp = client.post(
        "/api/cart/items",
        json={"dish_id": "D0001", "quantity": 1},
        headers=headers,
    )
    assert ok_resp.status_code == 201
    assert [i["dish_id"] for i in ok_resp.json()["items"]] == ["D0001"]

    # 4. Subsequent peanut-dish attempt leaves existing safe cart unchanged
    bad_after = client.post(
        "/api/cart/items",
        json={"dish_id": "D0010", "quantity": 1},
        headers=headers,
    )
    assert bad_after.status_code == 400
    final_cart = client.get("/api/cart", headers=headers).json()
    assert [i["dish_id"] for i in final_cart["items"]] == ["D0001"]
    assert final_cart["items"][0]["quantity"] == 1


def test_cart_fingerprint_mismatch_rejected(client, db_session):
    """Verify place_order rejects an unused confirmation_id if the cart fingerprint changed."""
    import pytest
    from app.models import Cart, CartItem, User
    from app.services import commerce

    _seed_sample_commerce_data(db_session)
    headers = _get_auth_headers(client, "fingerprint@example.com")
    user = db_session.query(User).filter(User.email == "fingerprint@example.com").first()

    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
    prev = client.post("/api/orders/preview", json={}, headers=headers)
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]

    # Mutate cart item directly in DB without marking OrderConfirmation.is_used = True
    cart = db_session.query(Cart).filter(Cart.user_id == user.id).first()
    cart_item = db_session.query(CartItem).filter(CartItem.cart_id == cart.id).first()
    cart_item.quantity = 2
    db_session.commit()

    with pytest.raises(commerce.CommerceError) as exc_info:
        commerce.place_order(db_session, user, conf_id)
    assert exc_info.value.status_code == 400
    assert "cart has changed" in exc_info.value.detail.lower()


def test_order_history_latest_three_lifetime_counts_and_clear_history(client, db_session):
    """Verify latest 3 orders, lifetime placed/cancelled counts, Clear History pruning, and user isolation."""
    from app.models import Order, User

    _seed_sample_commerce_data(db_session)
    headers_a = _get_auth_headers(client, "hist_a@example.com")
    headers_b = _get_auth_headers(client, "hist_b@example.com")
    user_a = db_session.query(User).filter(User.email == "hist_a@example.com").first()

    def _place_one(headers) -> int:
        assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers).status_code == 201
        prev = client.post("/api/orders/preview", json={}, headers=headers)
        assert prev.status_code == 200
        placed = client.post("/api/orders", json={"confirmation_id": prev.json()["confirmation_id"]}, headers=headers)
        assert placed.status_code == 201
        return placed.json()["order_id"]

    # Place 6 orders for User A:
    # o1: CANCELLED, o2: DELIVERED, o3: PLACED (active, older than latest 3), o4: PLACED, o5: CANCELLED, o6: PLACED
    o1 = _place_one(headers_a)
    assert client.post(f"/api/orders/{o1}/cancel", headers=headers_a).status_code == 200
    o2 = _place_one(headers_a)
    for _ in range(4):
        assert client.post(f"/api/orders/{o2}/advance", json={}, headers=headers_a).status_code == 200
    o3 = _place_one(headers_a)  # active PLACED
    o4 = _place_one(headers_a)
    o5 = _place_one(headers_a)
    assert client.post(f"/api/orders/{o5}/cancel", headers=headers_a).status_code == 200
    o6 = _place_one(headers_a)

    # User A gets latest 3 orders [o6, o5, o4] and lifetime counts 6 placed / 2 cancelled
    hist = client.get("/api/orders", headers=headers_a)
    assert hist.status_code == 200
    data = hist.json()
    assert [o["order_id"] for o in data["orders"]] == [o6, o5, o4]
    assert data["total_placed"] == 6
    assert data["total_cancelled"] == 2

    # User B has empty isolated history and cannot affect User A
    hist_b = client.get("/api/orders", headers=headers_b)
    assert hist_b.status_code == 200
    assert hist_b.json() == {"orders": [], "total_placed": 0, "total_cancelled": 0}
    assert client.delete("/api/orders/history", headers=headers_b).json()["cleared_count"] == 0

    # Add an item to User A's cart to confirm Clear History does not touch carts
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers_a).status_code == 201

    # Clear History hides ALL completed/cancelled orders (o1, o2, o5 — including o5 in latest 3!),
    # preserves active orders (o3, o4, o6), preserves lifetime counts (6 placed, 2 cancelled),
    # and does NOT permanently delete Order rows from the database.
    cleared = client.delete("/api/orders/history", headers=headers_a)
    assert cleared.status_code == 200
    cdata = cleared.json()
    assert cdata["cleared_count"] == 3
    assert [o["order_id"] for o in cdata["orders"]] == [o6, o4, o3]
    assert cdata["total_placed"] == 6
    assert cdata["total_cancelled"] == 2

    # Refreshing GET /api/orders does NOT restore cleared orders
    refreshed = client.get("/api/orders", headers=headers_a).json()
    assert [o["order_id"] for o in refreshed["orders"]] == [o6, o4, o3]
    assert refreshed["total_placed"] == 6
    assert refreshed["total_cancelled"] == 2

    # All 6 Order records remain intact in DB (soft-hidden per user, never permanently deleted)
    remaining_ids = {
        o.id for o in db_session.query(Order).filter(Order.user_id == user_a.id).all()
    }
    assert remaining_ids == {o1, o2, o3, o4, o5, o6}
    assert len(client.get("/api/cart", headers=headers_a).json()["items"]) == 1


def test_allergen_synonyms_unknown_metadata_rest_menu_and_search_filtering(client, db_session):
    """Verify wheat/milk/lactose/peanut/tree_nut normalization, unknown allergen safety, REST menu, and search filtering."""
    from app.models import Dish, Restaurant
    from app.services.guardrails import check_allergen_compatibility, normalize_allergen_term

    # 1. Synonym and plural normalization
    assert normalize_allergen_term("wheat") == "gluten"
    assert normalize_allergen_term("milk") == "dairy"
    assert normalize_allergen_term("lactose") == "dairy"
    assert normalize_allergen_term("peanuts") == "peanut"
    assert normalize_allergen_term("groundnuts") == "peanut"
    assert normalize_allergen_term("tree nuts") == "tree_nut"
    assert normalize_allergen_term("tree-nuts") == "tree_nut"

    # 2. Seed two Bengaluru veg restaurants:
    # R_SAFE has a genuinely allergen-free dish ([]) plus a gluten dish
    # R_UNSAFE has ONLY a milk/dairy dish and an unknown-allergen (None) dish
    _seed_sample_commerce_data(db_session)
    db_session.add(
        Restaurant(
            id="R_ALLERGEN_ONLY",
            name="Dairy Only Kitchen",
            city="Bengaluru",
            cuisine="North Indian",
            description="Veg dishes with dairy or unknown allergens",
            lat=12.97,
            lng=77.59,
            rating=4.6,
            open_hours="09:00-23:00",
            is_open=True,
            price_band="budget",
        )
    )
    db_session.add_all(
        [
            Dish(
                id="D_DAIRY_ONLY",
                restaurant_id="R_ALLERGEN_ONLY",
                name="Paneer Butter Masala",
                veg_type="veg",
                jain_friendly=False,
                spice_level=2,
                allergens=["dairy"],
                price=220.0,
                prep_minutes=15,
                rating=4.5,
            ),
            Dish(
                id="D_UNKNOWN_ALLERGEN",
                restaurant_id="R_ALLERGEN_ONLY",
                name="Mystery Thali",
                veg_type="veg",
                jain_friendly=False,
                spice_level=1,
                allergens=None,
                price=180.0,
                prep_minutes=15,
                rating=4.1,
            ),
            Dish(
                id="D_R1_UNKNOWN",
                restaurant_id="R001",
                name="Unverified Special",
                veg_type="veg",
                jain_friendly=False,
                spice_level=1,
                allergens=None,
                price=150.0,
                prep_minutes=10,
                rating=4.0,
            ),
        ]
    )
    db_session.commit()

    # Create user with custom synonym allergens: wheat (=gluten), milk (=dairy), peanuts, tree nuts
    headers = _get_auth_headers(client, "allergen_syn@example.com")
    prof_resp = client.post(
        "/api/profile",
        json={
            "address": "10 MG Road",
            "city": "Bengaluru",
            "diet": "veg",
            "allergens": ["wheat", "milk", "peanuts", "tree nuts"],
            "default_budget": 500,
        },
        headers=headers,
    )
    assert prof_resp.status_code == 201

    # 3. Unknown allergen metadata is rejected by check_allergen_compatibility & add_to_cart, while [] is allowed
    unknown_dish = db_session.query(Dish).filter(Dish.id == "D_UNKNOWN_ALLERGEN").first()
    assert check_allergen_compatibility(unknown_dish, ["wheat"]) is not None
    safe_dish = db_session.query(Dish).filter(Dish.id == "D0001").first()
    assert safe_dish.allergens == []
    assert check_allergen_compatibility(safe_dish, ["wheat", "milk"]) is None

    # 4. search_restaurants excludes R_ALLERGEN_ONLY because none of its dishes satisfy user's allergens
    search_resp = client.get("/api/restaurants", params={"veg_only": True}, headers=headers)
    assert search_resp.status_code == 200
    rest_ids = {r["id"] for r in search_resp.json()["restaurants"]}
    assert "R001" in rest_ids
    assert "R_ALLERGEN_ONLY" not in rest_ids

    # 5. REST GET /api/restaurants/R001/menu enforces saved profile allergens even without query params:
    # D0002 (gluten) excluded via 'wheat' synonym, D_R1_UNKNOWN (None) excluded as unverified, D0001 ([]) kept
    menu_resp = client.get("/api/restaurants/R001/menu", params={"veg_only": True}, headers=headers)
    assert menu_resp.status_code == 200
    dish_ids = [d["id"] for d in menu_resp.json()["dishes"]]
    assert dish_ids == ["D0001"]

    # 6. add_to_cart rejects unknown-allergen dish & dairy dish via milk synonym
    assert client.post("/api/cart/items", json={"dish_id": "D_UNKNOWN_ALLERGEN", "quantity": 1}, headers=headers).status_code == 400
    assert client.post("/api/cart/items", json={"dish_id": "D_DAIRY_ONLY", "quantity": 1}, headers=headers).status_code == 400
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers).status_code == 201


def test_high_value_order_requires_second_confirmation_in_backend_rest_and_db(client, db_session):
    """Verify >₹2,000 orders require a single-use high_value_confirmation_id in backend REST & DB schema."""
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import inspect
    from app.models import HighValueOrderConfirmation

    _seed_sample_commerce_data(db_session)
    headers_a = _get_auth_headers(client, "hv_a@example.com")
    headers_b = _get_auth_headers(client, "hv_b@example.com")

    # Verify table & foreign keys exist in DB schema (SQLite & PostgreSQL-compatible metadata)
    inspector = inspect(db_session.get_bind())
    assert "high_value_confirmations" in inspector.get_table_names()
    fk_targets = {fk["referred_table"] for fk in inspector.get_foreign_keys("high_value_confirmations")}
    assert {"order_confirmations", "users"}.issubset(fk_targets)

    # 1. Order <= 2000 (D0001 * 5 = 1715.0) succeeds with single confirmation
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 5}, headers=headers_a).status_code == 201
    prev_ok = client.post("/api/orders/preview", json={}, headers=headers_a)
    assert prev_ok.status_code == 200
    assert prev_ok.json()["requires_high_value_confirmation"] is False
    assert client.post("/api/orders", json={"confirmation_id": prev_ok.json()["confirmation_id"]}, headers=headers_a).status_code == 201

    # 2. High-value order (> 2000: D0001 * 10 = 2200.0)
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 10}, headers=headers_a).status_code == 201
    prev_hv = client.post("/api/orders/preview", json={}, headers=headers_a)
    assert prev_hv.status_code == 200
    conf_id = prev_hv.json()["confirmation_id"]
    assert prev_hv.json()["requires_high_value_confirmation"] is True

    # Direct REST POST /api/orders without high_value_confirmation_id MUST be rejected (400)
    bypass = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=headers_a)
    assert bypass.status_code == 400
    assert "second explicit confirmation" in bypass.json()["detail"].lower()

    # Issue high_value_confirmation_id via /api/orders/confirm-high-value
    hv_resp = client.post("/api/orders/confirm-high-value", json={"confirmation_id": conf_id}, headers=headers_a)
    assert hv_resp.status_code == 200
    hv_id = hv_resp.json()["high_value_confirmation_id"]
    assert hv_id.startswith("hvconf_")

    # Cross-user use of User A's tokens by User B is rejected (403)
    assert client.post("/api/orders", json={"confirmation_id": conf_id, "high_value_confirmation_id": hv_id}, headers=headers_b).status_code == 403

    # Cart change invalidates pending high_value_confirmation_id
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers_a).status_code == 201
    assert client.post("/api/orders", json={"confirmation_id": conf_id, "high_value_confirmation_id": hv_id}, headers=headers_a).status_code == 409

    # Fresh preview + confirm-high-value -> expired token is rejected
    prev_hv2 = client.post("/api/orders/preview", json={}, headers=headers_a).json()
    conf_id2 = prev_hv2["confirmation_id"]
    hv_id2 = client.post("/api/orders/confirm-high-value", json={"confirmation_id": conf_id2}, headers=headers_a).json()["high_value_confirmation_id"]
    hv_row = db_session.query(HighValueOrderConfirmation).filter(HighValueOrderConfirmation.id == hv_id2).first()
    hv_row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    assert client.post("/api/orders", json={"confirmation_id": conf_id2, "high_value_confirmation_id": hv_id2}, headers=headers_a).status_code == 400

    # Valid two-step placement succeeds, and replay is rejected (409)
    prev_hv3 = client.post("/api/orders/preview", json={}, headers=headers_a).json()
    conf_id3 = prev_hv3["confirmation_id"]
    hv_id3 = client.post("/api/orders/confirm-high-value", json={"confirmation_id": conf_id3}, headers=headers_a).json()["high_value_confirmation_id"]
    placed = client.post("/api/orders", json={"confirmation_id": conf_id3, "high_value_confirmation_id": hv_id3}, headers=headers_a)
    assert placed.status_code == 201
    assert client.post("/api/orders", json={"confirmation_id": conf_id3, "high_value_confirmation_id": hv_id3}, headers=headers_a).status_code == 409
