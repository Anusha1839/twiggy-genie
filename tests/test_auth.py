"""Tests for user registration, login, and password validation."""


def test_user_registration_and_me(client):
    resp = client.post(
        "/api/auth/signup",
        json={
            "email": "student@example.com",
            "password": "strongpassword123",
            "full_name": "Aarav Sharma",
        },
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["token_type"] == "bearer"
    assert data["email"] == "student@example.com"
    assert "access_token" in data

    me_resp = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {data['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "student@example.com"
    assert me_resp.json()["full_name"] == "Aarav Sharma"


def test_duplicate_email_registration_rejected(client):
    payload = {"email": "dup@example.com", "password": "password123"}
    first = client.post("/api/auth/signup", json=payload)
    assert first.status_code == 201

    second = client.post("/api/auth/signup", json=payload)
    assert second.status_code == 409


def test_user_login_success(client):
    client.post(
        "/api/auth/signup",
        json={"email": "login@example.com", "password": "mypassword123"},
    )
    resp = client.post(
        "/api/auth/login",
        json={"email": "login@example.com", "password": "mypassword123"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["token_type"] == "bearer"
    assert data["email"] == "login@example.com"
    assert data["access_token"]


def test_login_incorrect_password_rejected(client):
    client.post(
        "/api/auth/signup",
        json={"email": "wrongpw@example.com", "password": "correctpassword"},
    )
    resp = client.post(
        "/api/auth/login",
        json={"email": "wrongpw@example.com", "password": "incorrectpassword"},
    )
    assert resp.status_code == 401


def test_protected_route_requires_token(client):
    resp = client.get("/api/auth/me")
    assert resp.status_code == 401
