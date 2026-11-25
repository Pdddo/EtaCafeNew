"""Unit tests untuk endpoint root dan health check di app/main.py."""

import pytest

from app.core.config import settings


def test_root_get_returns_online_metadata_and_role_endpoints(client):
    # Arrange
    expected_role_keys = {"autentikasi", "pelanggan", "kasir", "dapur", "manajer"}

    # Act
    response = client.get("/")

    # Assert
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "online"
    assert body["docs_url"] == "/docs"
    assert body["version"] == settings.VERSION
    assert set(body["endpoints_by_role"].keys()) == expected_role_keys


def test_health_check_get_returns_status_ok(client):
    # Arrange & Act
    response = client.get("/health")

    # Assert
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("method", ["post", "put", "delete"])
def test_health_check_unsupported_http_methods_returns_405(client, method):
    # Arrange
    request_fn = getattr(client, method)

    # Act
    response = request_fn("/health")

    # Assert
    assert response.status_code == 405
