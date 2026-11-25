"""Unit tests untuk seluruh endpoint di app/api/v1/endpoints/dapur.py."""

from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.dapur import (
    detail_pesanan_dapur,
    mulai_memproses_pesanan,
    tandai_pesanan_selesai,
)
from app.models.models import OrderStatus


# =============================================================================
# RBAC Guards (/api/v1/dapur/*)
# =============================================================================


@pytest.mark.parametrize("role_key", ["pelanggan", "kasir", "manajer"])
def test_dapur_endpoints_non_dapur_role_returns_403(client, seed_users, auth_headers, role_key):
    # Arrange
    headers = auth_headers(seed_users[role_key])

    # Act
    response = client.get("/api/v1/dapur/orders/queue", headers=headers)

    # Assert
    assert response.status_code == 403


def test_dapur_endpoints_unauthenticated_returns_401(client):
    # Arrange & Act
    response = client.get("/api/v1/dapur/orders/queue")

    # Assert
    assert response.status_code == 401


# =============================================================================
# GET /api/v1/dapur/orders/queue (antrean_pesanan_dapur)
# =============================================================================


def test_antrean_pesanan_dapur_only_returns_confirmed_and_processing_in_fifo_order(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["dapur"])
    now = datetime.utcnow()

    order_factory(status=OrderStatus.MENUNGGU_KONFIRMASI)
    order_factory(status=OrderStatus.SELESAI, completed_at=now)
    order_factory(status=OrderStatus.DIBATALKAN, cancelled_at=now)

    order_later = order_factory(
        status=OrderStatus.DIKONFIRMASI,
        confirmed_at=now - timedelta(minutes=2),
    )
    order_earlier = order_factory(
        status=OrderStatus.SEDANG_DIPROSES,
        confirmed_at=now - timedelta(minutes=10),
        processing_at=now - timedelta(minutes=5),
    )

    # Act
    response = client.get("/api/v1/dapur/orders/queue", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert [o["id"] for o in data] == [order_earlier.id, order_later.id]
    assert {o["status"] for o in data} == {OrderStatus.DIKONFIRMASI, OrderStatus.SEDANG_DIPROSES}


def test_antrean_pesanan_dapur_empty_queue_returns_empty_list(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["dapur"])

    # Act
    response = client.get("/api/v1/dapur/orders/queue", headers=headers)

    # Assert
    assert response.status_code == 200
    assert response.json() == []


# =============================================================================
# GET /api/v1/dapur/orders/completed-today (pesanan_selesai_hari_ini)
# =============================================================================


def test_pesanan_selesai_hari_ini_default_returns_today_completed_orders(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["dapur"])
    now = datetime.utcnow()
    today_order = order_factory(status=OrderStatus.SELESAI, completed_at=now)
    order_factory(status=OrderStatus.SELESAI, completed_at=now - timedelta(days=3))
    order_factory(status=OrderStatus.DIKONFIRMASI, confirmed_at=now)

    # Act
    response = client.get("/api/v1/dapur/orders/completed-today", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert [o["id"] for o in data] == [today_order.id]


def test_pesanan_selesai_hari_ini_fallback_when_no_today_orders_returns_recent_completed(
    client, seed_users, auth_headers, order_factory
):
    # Arrange: Tidak ada pesanan selesai hari ini, hanya 2 hari lalu
    headers = auth_headers(seed_users["dapur"])
    old_order = order_factory(
        status=OrderStatus.SELESAI,
        completed_at=datetime.utcnow() - timedelta(days=2),
    )

    # Act
    response = client.get("/api/v1/dapur/orders/completed-today", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert [o["id"] for o in data] == [old_order.id]


def test_pesanan_selesai_hari_ini_with_target_date_filters_specific_day(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["dapur"])
    target_dt = datetime(2026, 5, 10, 14, 30, 0)
    other_dt = datetime(2026, 5, 11, 14, 30, 0)
    matched = order_factory(status=OrderStatus.SELESAI, completed_at=target_dt)
    order_factory(status=OrderStatus.SELESAI, completed_at=other_dt)

    # Act
    response = client.get(
        "/api/v1/dapur/orders/completed-today",
        headers=headers,
        params={"target_date": "2026-05-10"},
    )

    # Assert
    assert response.status_code == 200
    assert [o["id"] for o in response.json()] == [matched.id]


def test_pesanan_selesai_hari_ini_target_date_all_returns_all_completed(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["dapur"])
    o1 = order_factory(status=OrderStatus.SELESAI, completed_at=datetime(2026, 5, 1, 10, 0, 0))
    o2 = order_factory(status=OrderStatus.SELESAI, completed_at=datetime(2026, 5, 2, 10, 0, 0))

    # Act
    response = client.get(
        "/api/v1/dapur/orders/completed-today",
        headers=headers,
        params={"target_date": "all"},
    )

    # Assert
    assert response.status_code == 200
    assert {o["id"] for o in response.json()} == {o1.id, o2.id}


# =============================================================================
# GET /api/v1/dapur/orders/{order_id} (detail_pesanan_dapur)
# =============================================================================


def test_detail_pesanan_dapur_confirmed_order_returns_items_and_notes(
    client, seed_users, seed_catalog, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["dapur"])
    order = order_factory(
        status=OrderStatus.DIKONFIRMASI,
        menu_item=seed_catalog["menus"]["nasi"],
        quantity=1,
        notes="Pedas level 3, tanpa seledri",
    )

    # Act
    response = client.get(f"/api/v1/dapur/orders/{order.id}", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == order.id
    assert data["items"][0]["notes"] == "Pedas level 3, tanpa seledri"


def test_detail_pesanan_dapur_unconfirmed_order_returns_403_fr19(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["dapur"])
    order = order_factory(status=OrderStatus.MENUNGGU_KONFIRMASI)

    # Act
    response = client.get(f"/api/v1/dapur/orders/{order.id}", headers=headers)

    # Assert
    assert response.status_code == 403
    assert "FR-19" in response.json()["detail"]


def test_detail_pesanan_dapur_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        detail_pesanan_dapur(order_id=99999, db=db_session)

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Pesanan tidak ditemukan."


# =============================================================================
# PATCH /api/v1/dapur/orders/{order_id}/start-processing (mulai_memproses_pesanan)
# =============================================================================


def test_mulai_memproses_pesanan_confirmed_order_transitions_to_sedang_diproses(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["dapur"])
    order = order_factory(status=OrderStatus.DIKONFIRMASI, confirmed_at=datetime.utcnow())

    # Act
    response = client.patch(f"/api/v1/dapur/orders/{order.id}/start-processing", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == OrderStatus.SEDANG_DIPROSES
    assert data["processing_at"] is not None


@pytest.mark.parametrize(
    "invalid_status",
    [
        OrderStatus.MENUNGGU_KONFIRMASI,
        OrderStatus.SEDANG_DIPROSES,
        OrderStatus.SELESAI,
        OrderStatus.DIBATALKAN,
    ],
)
def test_mulai_memproses_pesanan_invalid_status_returns_400(
    client, seed_users, auth_headers, order_factory, invalid_status
):
    # Arrange
    headers = auth_headers(seed_users["dapur"])
    order = order_factory(status=invalid_status)

    # Act
    response = client.patch(f"/api/v1/dapur/orders/{order.id}/start-processing", headers=headers)

    # Assert
    assert response.status_code == 400
    assert "Hanya pesanan berstatus 'Dikonfirmasi'" in response.json()["detail"]


def test_mulai_memproses_pesanan_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        mulai_memproses_pesanan(order_id=99999, db=db_session)

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Pesanan tidak ditemukan."


# =============================================================================
# PATCH /api/v1/dapur/orders/{order_id}/complete (tandai_pesanan_selesai)
# =============================================================================


@pytest.mark.parametrize(
    "valid_start_status",
    [OrderStatus.DIKONFIRMASI, OrderStatus.SEDANG_DIPROSES],
)
def test_tandai_pesanan_selesai_valid_status_transitions_to_selesai(
    client, seed_users, auth_headers, order_factory, valid_start_status
):
    # Arrange
    headers = auth_headers(seed_users["dapur"])
    order = order_factory(status=valid_start_status)

    # Act
    response = client.patch(f"/api/v1/dapur/orders/{order.id}/complete", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == OrderStatus.SELESAI
    assert data["completed_at"] is not None


@pytest.mark.parametrize(
    "invalid_status",
    [OrderStatus.MENUNGGU_KONFIRMASI, OrderStatus.SELESAI, OrderStatus.DIBATALKAN],
)
def test_tandai_pesanan_selesai_invalid_status_returns_400(
    client, seed_users, auth_headers, order_factory, invalid_status
):
    # Arrange
    headers = auth_headers(seed_users["dapur"])
    order = order_factory(status=invalid_status)

    # Act
    response = client.patch(f"/api/v1/dapur/orders/{order.id}/complete", headers=headers)

    # Assert
    assert response.status_code == 400
    assert "belum diproses di dapur atau sudah selesai" in response.json()["detail"]


def test_tandai_pesanan_selesai_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        tandai_pesanan_selesai(order_id=99999, db=db_session)

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Pesanan tidak ditemukan."
