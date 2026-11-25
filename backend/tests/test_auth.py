"""Unit tests untuk seluruh endpoint di app/api/v1/endpoints/auth.py."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.auth import login, register_customer
from app.core.security import create_access_token, verify_password
from app.models.models import User
from app.schemas.schemas import LoginRequest, RegisterRequest


# =============================================================================
# POST /api/v1/auth/register (register_customer)
# =============================================================================


def test_register_customer_valid_payload_creates_pelanggan_and_hashes_password(client, db_session):
    # Arrange
    payload = {
        "name": "Andi Baru",
        "email_or_phone": "andi@etacafe.com",
        "password": "password123",
    }

    # Act
    response = client.post("/api/v1/auth/register", json=payload)

    # Assert
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == "Andi Baru"
    assert data["email_or_phone"] == "andi@etacafe.com"
    assert data["role"] == "pelanggan"
    assert "hashed_password" not in data

    saved_user = db_session.query(User).filter_by(email_or_phone="andi@etacafe.com").first()
    assert saved_user is not None
    assert saved_user.hashed_password != "password123"
    assert verify_password("password123", saved_user.hashed_password) is True


def test_register_customer_boundary_min_length_password_succeeds(client):
    # Arrange: batas minimum panjang password adalah 6 karakter
    payload = {
        "name": "Batas Enam",
        "email_or_phone": "081111222233",
        "password": "123456",
    }

    # Act
    response = client.post("/api/v1/auth/register", json=payload)

    # Assert
    assert response.status_code == 201
    assert response.json()["email_or_phone"] == "081111222233"


def test_register_customer_duplicate_email_returns_400(client, seed_users):
    # Arrange
    payload = {
        "name": "Duplikat",
        "email_or_phone": seed_users["pelanggan"].email_or_phone,
        "password": "password123",
    }

    # Act
    response = client.post("/api/v1/auth/register", json=payload)

    # Assert
    assert response.status_code == 400
    assert response.json()["detail"] == "Email atau nomor telepon sudah terdaftar."


def test_register_customer_duplicate_direct_call_raises_http_400(db_session, seed_users):
    # Arrange
    payload = RegisterRequest(
        name="Duplikat",
        email_or_phone=seed_users["pelanggan"].email_or_phone,
        password="password123",
    )

    # Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        register_customer(payload=payload, db=db_session)

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "Email atau nomor telepon sudah terdaftar."


@pytest.mark.parametrize(
    "invalid_payload",
    [
        {"name": "Pendek", "email_or_phone": "short@etacafe.com", "password": "12345"},
        {"name": "Kosong", "email_or_phone": "empty@etacafe.com", "password": ""},
        {"name": "TanpaEmail", "password": "password123"},
        {"email_or_phone": "noname@etacafe.com", "password": "password123"},
    ],
)
def test_register_customer_invalid_payload_returns_422(client, invalid_payload):
    # Arrange & Act
    response = client.post("/api/v1/auth/register", json=invalid_payload)

    # Assert
    assert response.status_code == 422


# =============================================================================
# POST /api/v1/auth/login (login)
# =============================================================================


@pytest.mark.parametrize("role_key", ["pelanggan", "kasir", "dapur", "manajer"])
def test_login_valid_credentials_all_roles_returns_bearer_token(client, seed_users, role_key):
    # Arrange
    user = seed_users[role_key]
    payload = {
        "username_or_email": user.email_or_phone,
        "password": "rahasia123",
    }

    # Act
    response = client.post("/api/v1/auth/login", json=payload)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str) and len(data["access_token"]) > 10
    assert data["user"]["email_or_phone"] == user.email_or_phone
    assert data["user"]["role"] == user.role


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("pelanggan@etacafe.com", "salahpassword"),
        ("pelanggan@etacafe.com", ""),
        ("tidakada@etacafe.com", "rahasia123"),
        ("", "rahasia123"),
    ],
)
def test_login_invalid_credentials_returns_401(client, seed_users, username, password):
    # Arrange
    payload = {"username_or_email": username, "password": password}

    # Act
    response = client.post("/api/v1/auth/login", json=payload)

    # Assert
    assert response.status_code == 401
    assert response.json()["detail"] == "Email/nomor telepon atau kata sandi tidak valid."


def test_login_wrong_password_direct_call_raises_http_401(db_session, seed_users):
    # Arrange
    payload = LoginRequest(
        username_or_email=seed_users["kasir"].email_or_phone,
        password="wrong-password",
    )

    # Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        login(payload=payload, db=db_session)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Email/nomor telepon atau kata sandi tidak valid."


def test_login_token_generator_mocked_returns_mocked_token(client, seed_users):
    # Arrange
    user = seed_users["manajer"]
    payload = {"username_or_email": user.email_or_phone, "password": "rahasia123"}

    with patch("app.api.v1.endpoints.auth.create_access_token", return_value="mocked.jwt.token") as mock_token:
        # Act
        response = client.post("/api/v1/auth/login", json=payload)

    # Assert
    assert response.status_code == 200
    assert response.json()["access_token"] == "mocked.jwt.token"
    mock_token.assert_called_once_with(data={"sub": user.email_or_phone, "role": "manajer"})


# =============================================================================
# GET /api/v1/auth/me (get_current_user_profile)
# =============================================================================


def test_get_current_user_profile_valid_token_returns_user_data(client, seed_users, auth_headers):
    # Arrange
    user = seed_users["pelanggan"]
    headers = auth_headers(user)

    # Act
    response = client.get("/api/v1/auth/me", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == user.id
    assert data["email_or_phone"] == user.email_or_phone
    assert data["role"] == "pelanggan"


def test_get_current_user_profile_missing_token_returns_401(client):
    # Arrange & Act
    response = client.get("/api/v1/auth/me")

    # Assert
    assert response.status_code == 401
    assert "Token otentikasi tidak ditemukan" in response.json()["detail"]


@pytest.mark.parametrize(
    ("token_builder", "expected_detail"),
    [
        (lambda: "invalid.jwt.token", "Token tidak valid atau telah kedaluwarsa."),
        (
            lambda: create_access_token(
                data={"sub": "pelanggan@etacafe.com", "role": "pelanggan"},
                expires_delta=timedelta(minutes=-5),
            ),
            "Token tidak valid atau telah kedaluwarsa.",
        ),
        (
            lambda: create_access_token(data={"role": "pelanggan"}),
            "Klaim token (sub) tidak ditemukan.",
        ),
        (
            lambda: create_access_token(data={"sub": "ghost@etacafe.com", "role": "pelanggan"}),
            "Pengguna pemilik token ini tidak ditemukan di sistem.",
        ),
    ],
)
def test_get_current_user_profile_invalid_token_states_returns_401(
    client, seed_users, token_builder, expected_detail
):
    # Arrange
    headers = {"Authorization": f"Bearer {token_builder()}"}

    # Act
    response = client.get("/api/v1/auth/me", headers=headers)

    # Assert
    assert response.status_code == 401
    assert response.json()["detail"] == expected_detail
