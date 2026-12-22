"""Tests for the competition evaluation endpoint POST /api/eval/token."""


def test_eval_token_creates_fresh_user_and_valid_bearer_token(client):
    payload = {
        "diet": "veg",
        "allergens": ["peanut"],
        "city": "Bengaluru",
        "budget": 300,
    }
    resp = client.post("/api/eval/token", json=payload)
    assert resp.status_code == 201
    data = resp.json()

    assert data["token_type"] == "bearer"
    assert data["access_token"]
    assert data["profile"]["diet"] == "veg"
    assert data["profile"]["allergens"] == ["peanut"]
    assert data["profile"]["city"] == "Bengaluru"
    assert data["profile"]["default_budget"] == 300

    # Verify the returned token authenticates against protected endpoints
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    me_resp = client.get("/api/auth/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["is_eval"] is True

    prof_resp = client.get("/api/profile", headers=headers)
    assert prof_resp.status_code == 200
    assert prof_resp.json()["city"] == "Bengaluru"


def test_eval_token_creates_distinct_users_per_call(client):
    first = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": [], "city": "Mumbai"},
    ).json()
    second = client.post(
        "/api/eval/token",
        json={"diet": "nonveg", "allergens": ["shellfish"], "city": "Chennai"},
    ).json()

    assert first["user_id"] != second["user_id"]
    assert first["email"] != second["email"]
    assert first["access_token"] != second["access_token"]


def test_eval_token_rejects_invalid_diet(client):
    resp = client.post(
        "/api/eval/token",
        json={"diet": "raw_food", "allergens": [], "city": "Delhi"},
    )
    assert resp.status_code == 422
