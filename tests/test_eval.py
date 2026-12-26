"""Tests for the competition evaluation endpoint POST /api/eval/token."""


def test_eval_token_creates_fresh_user_and_valid_bearer_token(client):
    payload = {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Hyderabad",
        "budget": 500,
    }
    resp = client.post("/api/eval/token", json=payload)
    assert resp.status_code == 201
    data = resp.json()

    # Exact required contract: {"token": "..."}
    assert list(data.keys()) == ["token"]
    assert isinstance(data["token"], str) and data["token"]

    # Verify the returned token authenticates against protected endpoints and saved profile
    headers = {"Authorization": f"Bearer {data['token']}"}
    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["is_eval"] is True

    prof_resp = client.get("/api/profile", headers=headers)
    assert prof_resp.status_code == 200
    profile = prof_resp.json()
    assert profile["diet"] == "veg"
    assert profile["allergens"] == ["peanut"]
    assert profile["city"] == "Hyderabad"
    assert profile["default_budget"] == 500


def test_eval_token_creates_distinct_users_per_call(client):
    first = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": [], "city": "Mumbai"},
    ).json()
    second = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": ["shellfish"], "city": "Chennai"},
    ).json()

    assert list(first.keys()) == ["token"]
    assert list(second.keys()) == ["token"]
    assert first["token"] != second["token"]

    me_first = client.get("/api/auth/me", headers={"Authorization": f"Bearer {first['token']}"}).json()
    me_second = client.get("/api/auth/me", headers={"Authorization": f"Bearer {second['token']}"}).json()
    assert me_first["id"] != me_second["id"]
    assert me_first["email"] != me_second["email"]


def test_eval_token_rejects_invalid_diet(client):
    resp = client.post(
        "/api/eval/token",
        json={"diet": "raw_food", "allergens": [], "city": "Delhi"},
    )
    assert resp.status_code == 422
