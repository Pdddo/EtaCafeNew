"""Unit tests untuk seluruh endpoint di app/api/v1/endpoints/pelanggan.py."""

from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.pelanggan import (
    batalkan_pesanan_mandiri,
    get_detail_menu,
    lacak_status_pesanan,
)
from app.models.models import MenuItem, OrderStatus, OrderType


# =============================================================================
# GET /api/v1/pelanggan/categories (get_kategori_menu)
# =============================================================================


def test_get_kategori_menu_seeded_db_returns_all_categories(client, seed_catalog):
    # Arrange & Act
    response = client.get("/api/v1/pelanggan/categories")

    # Assert
    assert response.status_code == 200
    slugs = {c["slug"] for c in response.json()}
    assert slugs == {"kopi-minuman", "makanan-utama", "kategori-kosong"}


def test_get_kategori_menu_empty_db_returns_empty_list(client):
    # Arrange & Act
    response = client.get("/api/v1/pelanggan/categories")

    # Assert
    assert response.status_code == 200
    assert response.json() == []


# =============================================================================
# GET /api/v1/pelanggan/promos (get_promo_aktif)
# =============================================================================


def test_get_promo_aktif_filters_out_inactive_promos(client, seed_catalog):
    # Arrange & Act
    response = client.get("/api/v1/pelanggan/promos")

    # Assert
    assert response.status_code == 200
    codes = {p["code"] for p in response.json()}
    assert codes == {"DISC10", "POTONG15K"}
    assert "NONAKTIF" not in codes


def test_get_promo_aktif_no_promos_returns_empty_list(client):
    # Arrange & Act
    response = client.get("/api/v1/pelanggan/promos")

    # Assert
    assert response.status_code == 200
    assert response.json() == []


# =============================================================================
# GET /api/v1/pelanggan/tables (get_daftar_meja)
# =============================================================================


@pytest.mark.parametrize(
    ("only_active", "expected_names"),
    [
        (True, ["Meja 1", "Meja 2"]),
        (False, ["Meja 1", "Meja 2", "Meja VIP"]),
    ],
)
def test_get_daftar_meja_only_active_flag_returns_expected_tables(
    client, only_active, expected_names
):
    # Arrange & Act
    response = client.get("/api/v1/pelanggan/tables", params={"only_active": only_active})

    # Assert
    assert response.status_code == 200
    assert [t["name"] for t in response.json()] == expected_names


def test_get_daftar_meja_mocked_empty_tables_returns_empty_list(client):
    # Arrange
    with patch("app.api.v1.endpoints.pelanggan.get_all_tables", return_value=[]):
        # Act
        response = client.get("/api/v1/pelanggan/tables")

    # Assert
    assert response.status_code == 200
    assert response.json() == []


# =============================================================================
# GET /api/v1/pelanggan/menu (get_katalog_menu)
# =============================================================================


def test_get_katalog_menu_no_filters_returns_all_items(client, seed_catalog):
    # Arrange & Act
    response = client.get("/api/v1/pelanggan/menu")

    # Assert
    assert response.status_code == 200
    assert len(response.json()) == 3


def test_get_katalog_menu_filter_by_category_returns_matching_items(client, seed_catalog):
    # Arrange
    kopi_cat_id = seed_catalog["categories"]["kopi"].id

    # Act
    response = client.get("/api/v1/pelanggan/menu", params={"kategori_id": kopi_cat_id})

    # Assert
    assert response.status_code == 200
    items = response.json()
    assert len(items) == 1
    assert items[0]["name"] == "Kopi Aren Spesial"


@pytest.mark.parametrize(
    ("search_term", "expected_count"),
    [
        ("kopi", 1),
        ("SPESIAL", 2),
        ("", 3),
        ("tidak-ada-menu-ini", 0),
    ],
)
def test_get_katalog_menu_search_query_case_insensitive(
    client, seed_catalog, search_term, expected_count
):
    # Arrange & Act
    response = client.get("/api/v1/pelanggan/menu", params={"search": search_term})

    # Assert
    assert response.status_code == 200
    assert len(response.json()) == expected_count


# =============================================================================
# GET /api/v1/pelanggan/menu/{menu_id} (get_detail_menu)
# =============================================================================


def test_get_detail_menu_valid_id_returns_menu_detail(client, seed_catalog):
    # Arrange
    kopi = seed_catalog["menus"]["kopi"]

    # Act
    response = client.get(f"/api/v1/pelanggan/menu/{kopi.id}")

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == kopi.id
    assert data["name"] == kopi.name
    assert data["stock"] == 10


def test_get_detail_menu_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        get_detail_menu(menu_id=99999, db=db_session)

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Item menu tidak ditemukan."


# =============================================================================
# POST /api/v1/pelanggan/orders (checkout_pesanan)
# =============================================================================


def test_checkout_pesanan_langsung_with_percentage_promo_calculates_totals_and_decrements_stock(
    client, db_session, seed_users, seed_catalog, auth_headers
):
    # Arrange: 2 x 20.000 = 40.000 -> DISC10 (-4.000) -> taxable 36.000 -> tax 3.600 + service 1.800 = 41.400
    kopi = seed_catalog["menus"]["kopi"]
    headers = auth_headers(seed_users["pelanggan"])
    payload = {
        "customer_name": "Budi",
        "customer_phone": "08123456789",
        "order_type": OrderType.LANGSUNG,
        "table_number": "Meja 1",  # Harus diabaikan (None) karena tipe 'langsung'
        "promo_code": " disc10 ",
        "payment_method": "QRIS",
        "items": [
            {"menu_item_id": kopi.id, "quantity": 2, "custom_notes": "Es sedikit"},
        ],
    }

    # Act
    response = client.post("/api/v1/pelanggan/orders", json=payload, headers=headers)

    # Assert
    assert response.status_code == 201
    data = response.json()
    assert data["customer_id"] == seed_users["pelanggan"].id
    assert data["table_number"] is None
    assert data["subtotal"] == 40000.0
    assert data["discount_amount"] == 4000.0
    assert data["promo_code"] == "DISC10"
    assert data["tax_amount"] == 3600.0
    assert data["service_fee"] == 1800.0
    assert data["total_amount"] == 41400.0
    assert data["status"] == OrderStatus.MENUNGGU_KONFIRMASI
    assert data["items"][0]["notes"] == "Es sedikit"

    db_session.refresh(kopi)
    assert kopi.stock == 8
    assert kopi.is_available is True


def test_checkout_pesanan_qr_meja_with_fixed_promo_depletes_exact_stock_and_auto_disables_menu(
    client, db_session, seed_catalog
):
    # Arrange: 2 x 30.000 = 60.000 (stok nasi == 2 -> pas habis!), POTONG15K (-15.000)
    # taxable 45.000 -> tax 4.500 + service 2.250 = 51.750
    nasi = seed_catalog["menus"]["nasi"]
    payload = {
        "customer_name": "Guest QR",
        "customer_phone": "08999999999",
        "order_type": OrderType.QR_MEJA,
        "table_number": "Meja 1",
        "promo_code": "POTONG15K",
        "payment_method": "Tunai",
        "items": [{"menu_item_id": nasi.id, "quantity": 2, "notes": "Tanpa acar"}],
    }

    # Act
    response = client.post("/api/v1/pelanggan/orders", json=payload)

    # Assert
    assert response.status_code == 201
    data = response.json()
    assert data["customer_id"] is None
    assert data["table_number"] == "Meja 1"
    assert data["discount_amount"] == 15000.0
    assert data["total_amount"] == 51750.0

    db_session.refresh(nasi)
    assert nasi.stock == 0
    assert nasi.is_available is False


@pytest.mark.parametrize(
    ("promo_code", "qty"),
    [
        ("DISC10", 1),     # subtotal 20.000 < min_order 40.000
        ("NONAKTIF", 2),   # promo tidak aktif
        ("TIDAKADA", 2),   # kode promo tidak terdaftar
    ],
)
def test_checkout_pesanan_ineligible_or_unknown_promo_applies_zero_discount(
    client, seed_catalog, promo_code, qty
):
    # Arrange
    kopi = seed_catalog["menus"]["kopi"]
    payload = {
        "customer_name": "Tanpa Diskon",
        "order_type": OrderType.LANGSUNG,
        "promo_code": promo_code,
        "items": [{"menu_item_id": kopi.id, "quantity": qty}],
    }

    # Act
    response = client.post("/api/v1/pelanggan/orders", json=payload)

    # Assert
    assert response.status_code == 201
    data = response.json()
    assert data["discount_amount"] == 0.0
    assert data["promo_code"] is None


@pytest.mark.parametrize(
    ("overrides", "expected_status", "expected_snippet"),
    [
        ({"items": []}, 400, "Keranjang belanja kosong"),
        ({"order_type": "delivery"}, 400, "Tipe pesanan tidak valid"),
        ({"order_type": OrderType.QR_MEJA, "table_number": None}, 400, "wajib menyertakan nomor meja"),
        ({"order_type": OrderType.QR_MEJA, "table_number": "Meja VIP"}, 400, "sedang dalam pemeliharaan"),
        ({"items": [{"menu_item_id": 99999, "quantity": 1}]}, 404, "tidak ditemukan"),
    ],
)
def test_checkout_pesanan_invalid_business_rules_returns_error(
    client, seed_catalog, overrides, expected_status, expected_snippet
):
    # Arrange
    kopi = seed_catalog["menus"]["kopi"]
    payload = {
        "customer_name": "Tester",
        "order_type": OrderType.LANGSUNG,
        "items": [{"menu_item_id": kopi.id, "quantity": 1}],
        **overrides,
    }

    # Act
    response = client.post("/api/v1/pelanggan/orders", json=payload)

    # Assert
    assert response.status_code == expected_status
    assert expected_snippet in response.json()["detail"]


def test_checkout_pesanan_unavailable_menu_returns_400(client, seed_catalog):
    # Arrange
    habis = seed_catalog["menus"]["habis"]
    payload = {
        "customer_name": "Tester",
        "order_type": OrderType.LANGSUNG,
        "items": [{"menu_item_id": habis.id, "quantity": 1}],
    }

    # Act
    response = client.post("/api/v1/pelanggan/orders", json=payload)

    # Assert
    assert response.status_code == 400
    assert "sedang tidak tersedia / stok habis" in response.json()["detail"]


def test_checkout_pesanan_quantity_exceeds_stock_returns_400(client, seed_catalog):
    # Arrange: stok nasi hanya 2, pesan 3
    nasi = seed_catalog["menus"]["nasi"]
    payload = {
        "customer_name": "Tester",
        "order_type": OrderType.LANGSUNG,
        "items": [{"menu_item_id": nasi.id, "quantity": 3}],
    }

    # Act
    response = client.post("/api/v1/pelanggan/orders", json=payload)

    # Assert
    assert response.status_code == 400
    assert "tidak mencukupi" in response.json()["detail"]


def test_checkout_pesanan_zero_quantity_returns_422(client, seed_catalog):
    # Arrange
    kopi = seed_catalog["menus"]["kopi"]
    payload = {
        "customer_name": "Tester",
        "order_type": OrderType.LANGSUNG,
        "items": [{"menu_item_id": kopi.id, "quantity": 0}],
    }

    # Act
    response = client.post("/api/v1/pelanggan/orders", json=payload)

    # Assert
    assert response.status_code == 422


# =============================================================================
# GET /api/v1/pelanggan/orders/history (riwayat_pesanan_pelanggan)
# =============================================================================


def test_riwayat_pesanan_pelanggan_logged_in_returns_only_own_orders(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    p1 = seed_users["pelanggan"]
    p2 = seed_users["pelanggan2"]
    own_order = order_factory(customer_id=p1.id, customer_phone="08111")
    order_factory(customer_id=p2.id, customer_phone="08222")

    # Act
    response = client.get("/api/v1/pelanggan/orders/history", headers=auth_headers(p1))

    # Assert
    assert response.status_code == 200
    assert [o["id"] for o in response.json()] == [own_order.id]


def test_riwayat_pesanan_pelanggan_guest_filtered_by_phone_returns_matching_orders(
    client, order_factory
):
    # Arrange
    matched = order_factory(customer_phone="08123456000")
    order_factory(customer_phone="08987654000")

    # Act
    response = client.get(
        "/api/v1/pelanggan/orders/history",
        params={"customer_phone": "08123456000"},
    )

    # Assert
    assert response.status_code == 200
    assert [o["id"] for o in response.json()] == [matched.id]


# =============================================================================
# GET /api/v1/pelanggan/orders/{order_id}/status (lacak_status_pesanan)
# =============================================================================


def test_lacak_status_pesanan_owner_returns_order_status(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    p1 = seed_users["pelanggan"]
    order = order_factory(customer_id=p1.id, status=OrderStatus.SEDANG_DIPROSES)

    # Act
    response = client.get(
        f"/api/v1/pelanggan/orders/{order.id}/status",
        headers=auth_headers(p1),
    )

    # Assert
    assert response.status_code == 200
    assert response.json()["status"] == OrderStatus.SEDANG_DIPROSES


def test_lacak_status_pesanan_other_pelanggan_returns_403(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    order = order_factory(customer_id=seed_users["pelanggan"].id)

    # Act
    response = client.get(
        f"/api/v1/pelanggan/orders/{order.id}/status",
        headers=auth_headers(seed_users["pelanggan2"]),
    )

    # Assert
    assert response.status_code == 403
    assert "tidak memiliki akses" in response.json()["detail"]


def test_lacak_status_pesanan_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        lacak_status_pesanan(order_id=99999, db=db_session, user=None)

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Pesanan tidak ditemukan."


# =============================================================================
# POST /api/v1/pelanggan/orders/{order_id}/cancel (batalkan_pesanan_mandiri)
# =============================================================================


def test_batalkan_pesanan_mandiri_pending_order_restores_stock_and_reenables_depleted_menu(
    client, db_session, seed_users, seed_catalog, auth_headers, order_factory
):
    # Arrange: Menu habis (stock=0, is_available=False) karena dibeli di pesanan pending ini
    habis: MenuItem = seed_catalog["menus"]["habis"]
    p1 = seed_users["pelanggan"]
    order = order_factory(
        customer_id=p1.id,
        status=OrderStatus.MENUNGGU_KONFIRMASI,
        menu_item=habis,
        quantity=3,
    )

    # Act
    response = client.post(
        f"/api/v1/pelanggan/orders/{order.id}/cancel",
        headers=auth_headers(p1),
    )

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == OrderStatus.DIBATALKAN
    assert data["cancelled_at"] is not None

    db_session.refresh(habis)
    assert habis.stock == 3
    assert habis.is_available is True


def test_batalkan_pesanan_mandiri_other_pelanggan_returns_403(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    order = order_factory(
        customer_id=seed_users["pelanggan"].id,
        status=OrderStatus.MENUNGGU_KONFIRMASI,
    )

    # Act
    response = client.post(
        f"/api/v1/pelanggan/orders/{order.id}/cancel",
        headers=auth_headers(seed_users["pelanggan2"]),
    )

    # Assert
    assert response.status_code == 403
    assert "tidak memiliki izin membatalkan" in response.json()["detail"]


@pytest.mark.parametrize(
    "locked_status",
    [OrderStatus.DIKONFIRMASI, OrderStatus.SEDANG_DIPROSES, OrderStatus.SELESAI, OrderStatus.DIBATALKAN],
)
def test_batalkan_pesanan_mandiri_non_pending_status_returns_400_br03(
    client, seed_users, auth_headers, order_factory, locked_status
):
    # Arrange
    p1 = seed_users["pelanggan"]
    order = order_factory(customer_id=p1.id, status=locked_status)

    # Act
    response = client.post(
        f"/api/v1/pelanggan/orders/{order.id}/cancel",
        headers=auth_headers(p1),
    )

    # Assert
    assert response.status_code == 400
    assert "BR-03" in response.json()["detail"]


def test_batalkan_pesanan_mandiri_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        batalkan_pesanan_mandiri(order_id=99999, db=db_session, user=None)

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Pesanan tidak ditemukan."
