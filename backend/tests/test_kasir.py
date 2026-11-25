"""Unit tests untuk seluruh endpoint di app/api/v1/endpoints/kasir.py."""

from datetime import datetime

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.kasir import (
    cetak_struk_transaksi,
    detail_pesanan_kasir,
    konfirmasi_pesanan_kasir,
)
from app.models.models import OrderStatus, OrderType


# =============================================================================
# RBAC Guards (/api/v1/kasir/*)
# =============================================================================


@pytest.mark.parametrize("role_key", ["pelanggan", "dapur", "manajer"])
def test_kasir_endpoints_non_kasir_role_returns_403(client, seed_users, auth_headers, role_key):
    # Arrange
    headers = auth_headers(seed_users[role_key])

    # Act
    response = client.get("/api/v1/kasir/orders/queue", headers=headers)

    # Assert
    assert response.status_code == 403
    assert "Akses ditolak" in response.json()["detail"]


def test_kasir_endpoints_unauthenticated_returns_401(client):
    # Arrange & Act
    response = client.get("/api/v1/kasir/orders/queue")

    # Assert
    assert response.status_code == 401


# =============================================================================
# GET /api/v1/kasir/orders/queue (antrean_pesanan_masuk_kasir)
# =============================================================================


@pytest.mark.parametrize(
    ("status_filter", "expected_status_set"),
    [
        (None, {OrderStatus.MENUNGGU_KONFIRMASI}),
        ("menunggu", {OrderStatus.MENUNGGU_KONFIRMASI}),
        ("dikonfirmasi", {OrderStatus.DIKONFIRMASI}),
        ("proses", {OrderStatus.SEDANG_DIPROSES}),
        ("sedang_diproses", {OrderStatus.SEDANG_DIPROSES}),
        ("selesai", {OrderStatus.SELESAI}),
        ("dibatalkan", {OrderStatus.DIBATALKAN}),
        ("batal", {OrderStatus.DIBATALKAN}),
        ("all", {
            OrderStatus.MENUNGGU_KONFIRMASI,
            OrderStatus.DIKONFIRMASI,
            OrderStatus.SEDANG_DIPROSES,
            OrderStatus.SELESAI,
            OrderStatus.DIBATALKAN,
        }),
    ],
)
def test_antrean_pesanan_masuk_kasir_status_filters_returns_matching_orders(
    client, seed_users, auth_headers, order_factory, status_filter, expected_status_set
):
    # Arrange
    headers = auth_headers(seed_users["kasir"])
    order_factory(status=OrderStatus.MENUNGGU_KONFIRMASI)
    order_factory(status=OrderStatus.DIKONFIRMASI)
    order_factory(status=OrderStatus.SEDANG_DIPROSES)
    order_factory(status=OrderStatus.SELESAI)
    order_factory(status=OrderStatus.DIBATALKAN)

    params = {} if status_filter is None else {"status_filter": status_filter}

    # Act
    response = client.get("/api/v1/kasir/orders/queue", headers=headers, params=params)

    # Assert
    assert response.status_code == 200
    statuses = {order["status"] for order in response.json()}
    assert statuses == expected_status_set


def test_antrean_pesanan_masuk_kasir_empty_db_returns_empty_list(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["kasir"])

    # Act
    response = client.get("/api/v1/kasir/orders/queue", headers=headers)

    # Assert
    assert response.status_code == 200
    assert response.json() == []


# =============================================================================
# GET /api/v1/kasir/orders/{order_id} (detail_pesanan_kasir)
# =============================================================================


def test_detail_pesanan_kasir_existing_qr_order_returns_table_and_items(
    client, seed_users, seed_catalog, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["kasir"])
    order = order_factory(
        order_type=OrderType.QR_MEJA,
        table_number="Meja 2",
        menu_item=seed_catalog["menus"]["kopi"],
        quantity=2,
        notes="Less sugar",
    )

    # Act
    response = client.get(f"/api/v1/kasir/orders/{order.id}", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == order.id
    assert data["order_type"] == OrderType.QR_MEJA
    assert data["table_number"] == "Meja 2"
    assert len(data["items"]) == 1
    assert data["items"][0]["notes"] == "Less sugar"


def test_detail_pesanan_kasir_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        detail_pesanan_kasir(order_id=99999, db=db_session)

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Pesanan tidak ditemukan."


# =============================================================================
# POST /api/v1/kasir/orders/{order_id}/confirm (konfirmasi_pesanan_kasir)
# =============================================================================


def test_konfirmasi_pesanan_kasir_pending_order_transitions_to_dikonfirmasi(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["kasir"])
    order = order_factory(status=OrderStatus.MENUNGGU_KONFIRMASI)

    # Act
    response = client.post(f"/api/v1/kasir/orders/{order.id}/confirm", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == OrderStatus.DIKONFIRMASI
    assert data["confirmed_at"] is not None


@pytest.mark.parametrize(
    "invalid_status",
    [
        OrderStatus.DIKONFIRMASI,
        OrderStatus.SEDANG_DIPROSES,
        OrderStatus.SELESAI,
        OrderStatus.DIBATALKAN,
    ],
)
def test_konfirmasi_pesanan_kasir_non_pending_order_returns_400(
    client, seed_users, auth_headers, order_factory, invalid_status
):
    # Arrange
    headers = auth_headers(seed_users["kasir"])
    order = order_factory(status=invalid_status)

    # Act
    response = client.post(f"/api/v1/kasir/orders/{order.id}/confirm", headers=headers)

    # Assert
    assert response.status_code == 400
    assert response.json()["detail"] == "Pesanan ini sudah dikonfirmasi atau telah dibatalkan."


def test_konfirmasi_pesanan_kasir_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        konfirmasi_pesanan_kasir(order_id=99999, db=db_session)

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Pesanan tidak ditemukan."


# =============================================================================
# GET /api/v1/kasir/orders/{order_id}/receipt (cetak_struk_transaksi)
# =============================================================================


def test_cetak_struk_transaksi_confirmed_order_returns_complete_receipt(
    client, seed_users, seed_catalog, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["kasir"])
    order = order_factory(
        status=OrderStatus.DIKONFIRMASI,
        order_type=OrderType.LANGSUNG,
        table_number=None,
        menu_item=seed_catalog["menus"]["kopi"],
        quantity=2,
        confirmed_at=datetime.utcnow(),
    )

    # Act
    response = client.get(f"/api/v1/kasir/orders/{order.id}/receipt", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["no_pesanan"] == order.order_number
    assert data["meja"] == "Langsung Kasir"
    assert data["subtotal"] == 40000.0
    assert data["pajak_10_persen"] == 4000.0
    assert data["biaya_layanan_5_persen"] == 2000.0
    assert data["total_bayar"] == 46000.0
    assert len(data["items"]) == 1
    assert data["items"][0]["nama_menu"] == "Kopi Aren Spesial"


def test_cetak_struk_transaksi_unconfirmed_order_returns_400_br08(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["kasir"])
    order = order_factory(status=OrderStatus.MENUNGGU_KONFIRMASI)

    # Act
    response = client.get(f"/api/v1/kasir/orders/{order.id}/receipt", headers=headers)

    # Assert
    assert response.status_code == 400
    assert "BR-08" in response.json()["detail"]


def test_cetak_struk_transaksi_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        cetak_struk_transaksi(order_id=99999, db=db_session)

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Pesanan tidak ditemukan."
