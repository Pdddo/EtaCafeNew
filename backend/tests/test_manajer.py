"""Unit tests untuk seluruh 25 endpoint di app/api/v1/endpoints/manajer.py."""

import csv
import io
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.api.v1.endpoints.manajer import (
    atur_ketersediaan_menu,
    atur_stok_menu,
    hapus_kategori,
    hapus_menu,
    hapus_pengguna,
    hapus_promo,
    toggle_status_promo,
    ubah_data_menu,
    ubah_kategori,
    ubah_promo,
)
from app.models.models import Category, MenuItem, Order, OrderStatus, Promo, User
from app.schemas.schemas import CategoryCreate, MenuItemUpdate, PromoCreate


# =============================================================================
# RBAC Guards (/api/v1/manajer/*)
# =============================================================================


@pytest.mark.parametrize("role_key", ["pelanggan", "kasir", "dapur"])
def test_manajer_endpoints_non_manajer_role_returns_403(client, seed_users, auth_headers, role_key):
    # Arrange
    headers = auth_headers(seed_users[role_key])

    # Act
    response = client.get("/api/v1/manajer/menus", headers=headers)

    # Assert
    assert response.status_code == 403


def test_manajer_endpoints_unauthenticated_returns_401(client):
    # Arrange & Act
    response = client.get("/api/v1/manajer/menus")

    # Assert
    assert response.status_code == 401


# =============================================================================
# 1. MANAJEMEN MENU (GET, POST, PUT, PATCH stock, PATCH availability, DELETE)
# =============================================================================


def test_daftar_seluruh_menu_returns_all_menus(client, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.get("/api/v1/manajer/menus", headers=headers)

    # Assert
    assert response.status_code == 200
    assert len(response.json()) == 3


@pytest.mark.parametrize(
    ("input_stock", "input_available", "expected_stock", "expected_available"),
    [
        (15, True, 15, True),
        (0, True, 0, False),  # Stok 0 memaksa is_available=False
    ],
)
def test_tambah_menu_baru_syncs_availability_with_stock(
    client,
    seed_users,
    seed_catalog,
    auth_headers,
    input_stock,
    input_available,
    expected_stock,
    expected_available,
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    payload = {
        "name": "Es Matcha Baru",
        "category_id": seed_catalog["categories"]["kopi"].id,
        "price": 25000,
        "stock": input_stock,
        "is_available": input_available,
    }

    # Act
    response = client.post("/api/v1/manajer/menus", json=payload, headers=headers)

    # Assert
    assert response.status_code == 201
    data = response.json()
    assert data["stock"] == expected_stock
    assert data["is_available"] is expected_available


def test_tambah_menu_baru_nonexistent_category_returns_400(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    payload = {
        "name": "Menu Kategori Hilang",
        "category_id": 99999,
        "price": 15000,
        "stock": 10,
    }

    # Act
    response = client.post("/api/v1/manajer/menus", json=payload, headers=headers)

    # Assert
    assert response.status_code == 400
    assert "tidak ditemukan" in response.json()["detail"]


def test_tambah_menu_baru_negative_stock_returns_422(client, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    payload = {
        "name": "Stok Minus",
        "category_id": seed_catalog["categories"]["kopi"].id,
        "price": 15000,
        "stock": -5,
    }

    # Act
    response = client.post("/api/v1/manajer/menus", json=payload, headers=headers)

    # Assert
    assert response.status_code == 422


def test_ubah_data_menu_set_stock_zero_disables_and_restock_reenables(
    client, seed_users, seed_catalog, auth_headers
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    kopi = seed_catalog["menus"]["kopi"]

    # Act 1: set stok ke 0 -> otomatis tidak tersedia
    res_zero = client.put(
        f"/api/v1/manajer/menus/{kopi.id}",
        json={"stock": 0, "price": 21000},
        headers=headers,
    )
    # Act 2: isi stok kembali dari 0 ke 12 tanpa menyertakan is_available -> otomatis aktif
    res_restock = client.put(
        f"/api/v1/manajer/menus/{kopi.id}",
        json={"stock": 12},
        headers=headers,
    )

    # Assert
    assert res_zero.status_code == 200
    assert res_zero.json()["stock"] == 0
    assert res_zero.json()["is_available"] is False
    assert res_zero.json()["price"] == 21000.0

    assert res_restock.status_code == 200
    assert res_restock.json()["stock"] == 12
    assert res_restock.json()["is_available"] is True


def test_ubah_data_menu_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        ubah_data_menu(menu_id=99999, payload=MenuItemUpdate(name="X"), db=db_session)

    assert exc_info.value.status_code == 404


def test_atur_stok_menu_zero_disables_and_positive_reenables(
    client, seed_users, seed_catalog, auth_headers
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    kopi = seed_catalog["menus"]["kopi"]

    # Act
    res_empty = client.patch(
        f"/api/v1/manajer/menus/{kopi.id}/stock", params={"stock": 0}, headers=headers
    )
    res_refill = client.patch(
        f"/api/v1/manajer/menus/{kopi.id}/stock", params={"stock": 7}, headers=headers
    )

    # Assert
    assert res_empty.status_code == 200
    assert res_empty.json()["stock"] == 0
    assert res_empty.json()["is_available"] is False

    assert res_refill.status_code == 200
    assert res_refill.json()["stock"] == 7
    assert res_refill.json()["is_available"] is True


def test_atur_stok_menu_negative_returns_422(client, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    kopi = seed_catalog["menus"]["kopi"]

    # Act
    response = client.patch(
        f"/api/v1/manajer/menus/{kopi.id}/stock", params={"stock": -1}, headers=headers
    )

    # Assert
    assert response.status_code == 422


def test_atur_stok_menu_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        atur_stok_menu(menu_id=99999, stock=5, db=db_session)

    assert exc_info.value.status_code == 404


def test_atur_ketersediaan_menu_valid_toggle_updates_flag(
    client, seed_users, seed_catalog, auth_headers
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    kopi = seed_catalog["menus"]["kopi"]

    # Act
    res_off = client.patch(
        f"/api/v1/manajer/menus/{kopi.id}/availability",
        params={"is_available": False},
        headers=headers,
    )
    res_on = client.patch(
        f"/api/v1/manajer/menus/{kopi.id}/availability",
        params={"is_available": True},
        headers=headers,
    )

    # Assert
    assert res_off.status_code == 200
    assert res_off.json()["is_available"] is False
    assert res_on.status_code == 200
    assert res_on.json()["is_available"] is True


def test_atur_ketersediaan_menu_enable_when_stock_zero_returns_400(
    client, seed_users, seed_catalog, auth_headers
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    habis = seed_catalog["menus"]["habis"]

    # Act
    response = client.patch(
        f"/api/v1/manajer/menus/{habis.id}/availability",
        params={"is_available": True},
        headers=headers,
    )

    # Assert
    assert response.status_code == 400
    assert "stok sedang habis (0)" in response.json()["detail"]


def test_atur_ketersediaan_menu_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        atur_ketersediaan_menu(menu_id=99999, is_available=False, db=db_session)

    assert exc_info.value.status_code == 404


def test_hapus_menu_never_ordered_deletes_permanently(
    client, db_session, seed_users, seed_catalog, auth_headers
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    kopi = seed_catalog["menus"]["kopi"]

    # Act
    response = client.delete(f"/api/v1/manajer/menus/{kopi.id}", headers=headers)

    # Assert
    assert response.status_code == 200
    assert response.json()["deleted"] is True
    assert response.json()["deactivated"] is False
    assert db_session.query(MenuItem).filter_by(id=kopi.id).first() is None


def test_hapus_menu_with_order_history_soft_deactivates_instead_of_deleting(
    client, db_session, seed_users, seed_catalog, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    kopi = seed_catalog["menus"]["kopi"]
    order_factory(menu_item=kopi, quantity=1)

    # Act
    response = client.delete(f"/api/v1/manajer/menus/{kopi.id}", headers=headers)

    # Assert
    assert response.status_code == 200
    assert response.json()["deleted"] is False
    assert response.json()["deactivated"] is True

    db_session.refresh(kopi)
    assert kopi.is_available is False


def test_hapus_menu_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        hapus_menu(menu_id=99999, db=db_session)

    assert exc_info.value.status_code == 404


# =============================================================================
# 2. MANAJEMEN KATEGORI (GET, POST, PUT, DELETE)
# =============================================================================


def test_daftar_kategori_returns_all_categories(client, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.get("/api/v1/manajer/categories", headers=headers)

    # Assert
    assert response.status_code == 200
    assert len(response.json()) == 3


def test_tambah_kategori_valid_creates_category(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    payload = {"name": "Es Krim", "slug": "es-krim"}

    # Act
    response = client.post("/api/v1/manajer/categories", json=payload, headers=headers)

    # Assert
    assert response.status_code == 201
    assert response.json()["slug"] == "es-krim"


def test_tambah_kategori_duplicate_slug_returns_400(client, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    payload = {"name": "Duplikat Slug", "slug": "kopi-minuman"}

    # Act
    response = client.post("/api/v1/manajer/categories", json=payload, headers=headers)

    # Assert
    assert response.status_code == 400
    assert "sudah dipakai" in response.json()["detail"]


def test_ubah_kategori_valid_updates_name_and_slug(client, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    cat = seed_catalog["categories"]["kosong"]

    # Act
    response = client.put(
        f"/api/v1/manajer/categories/{cat.id}",
        json={"name": "Minuman Dingin", "slug": "minuman-dingin"},
        headers=headers,
    )

    # Assert
    assert response.status_code == 200
    assert response.json()["name"] == "Minuman Dingin"
    assert response.json()["slug"] == "minuman-dingin"


def test_ubah_kategori_duplicate_returns_400(client, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    cat_kosong = seed_catalog["categories"]["kosong"]

    # Act
    response = client.put(
        f"/api/v1/manajer/categories/{cat_kosong.id}",
        json={"name": "Kopi & Minuman", "slug": "kopi-minuman"},
        headers=headers,
    )

    # Assert
    assert response.status_code == 400


def test_ubah_kategori_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        ubah_kategori(
            category_id=99999,
            payload=CategoryCreate(name="A", slug="a"),
            db=db_session,
        )

    assert exc_info.value.status_code == 404


def test_hapus_kategori_empty_category_returns_204(
    client, db_session, seed_users, seed_catalog, auth_headers
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    cat_kosong = seed_catalog["categories"]["kosong"]

    # Act
    response = client.delete(f"/api/v1/manajer/categories/{cat_kosong.id}", headers=headers)

    # Assert
    assert response.status_code == 204
    assert db_session.query(Category).filter_by(id=cat_kosong.id).first() is None


def test_hapus_kategori_with_existing_menus_returns_400(
    client, seed_users, seed_catalog, auth_headers
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    cat_kopi = seed_catalog["categories"]["kopi"]

    # Act
    response = client.delete(f"/api/v1/manajer/categories/{cat_kopi.id}", headers=headers)

    # Assert
    assert response.status_code == 400
    assert "masih memiliki" in response.json()["detail"]


def test_hapus_kategori_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        hapus_kategori(category_id=99999, db=db_session)

    assert exc_info.value.status_code == 404


# =============================================================================
# 3. MANAJEMEN PENGGUNA (GET, POST, DELETE)
# =============================================================================


def test_daftar_pengguna_returns_all_users(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.get("/api/v1/manajer/users", headers=headers)

    # Assert
    assert response.status_code == 200
    assert len(response.json()) == len(seed_users)


def test_tambah_pengguna_valid_creates_staff_account(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    payload = {
        "name": "Kasir Shift Malam",
        "email_or_phone": "kasir2@etacafe.com",
        "role": "kasir",
        "password": "password123",
    }

    # Act
    response = client.post("/api/v1/manajer/users", json=payload, headers=headers)

    # Assert
    assert response.status_code == 201
    assert response.json()["role"] == "kasir"
    assert response.json()["email_or_phone"] == "kasir2@etacafe.com"


def test_tambah_pengguna_duplicate_email_returns_400(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    payload = {
        "name": "Duplikat",
        "email_or_phone": seed_users["kasir"].email_or_phone,
        "role": "kasir",
        "password": "password123",
    }

    # Act
    response = client.post("/api/v1/manajer/users", json=payload, headers=headers)

    # Assert
    assert response.status_code == 400
    assert response.json()["detail"] == "Email atau nomor telepon sudah terdaftar."


def test_hapus_pengguna_with_orders_deletes_user_and_unlinks_customer_fk(
    client, db_session, seed_users, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    pelanggan = seed_users["pelanggan"]
    order = order_factory(customer_id=pelanggan.id, status=OrderStatus.SELESAI)

    # Act
    response = client.delete(f"/api/v1/manajer/users/{pelanggan.id}", headers=headers)

    # Assert
    assert response.status_code == 204
    assert db_session.query(User).filter_by(id=pelanggan.id).first() is None

    db_session.refresh(order)
    assert order.customer_id is None  # Integritas riwayat pesanan tetap terjaga


def test_hapus_pengguna_self_account_returns_400(client, seed_users, auth_headers):
    # Arrange
    manajer = seed_users["manajer"]

    # Act
    response = client.delete(
        f"/api/v1/manajer/users/{manajer.id}",
        headers=auth_headers(manajer),
    )

    # Assert
    assert response.status_code == 400
    assert "akun Anda sendiri" in response.json()["detail"]


def test_hapus_pengguna_last_manager_direct_call_raises_400(db_session, seed_users):
    # Arrange: Simulasi caller berbeda ID tetapi hanya ada 1 manajer di DB
    only_manager = seed_users["manajer"]
    fake_caller = User(id=9999, name="Ghost", email_or_phone="g@e.com", hashed_password="x", role="manajer")

    # Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        hapus_pengguna(user_id=only_manager.id, db=db_session, current=fake_caller)

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "Tidak dapat menghapus manajer terakhir."


def test_hapus_pengguna_not_found_raises_404(db_session, seed_users):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        hapus_pengguna(user_id=99999, db=db_session, current=seed_users["manajer"])

    assert exc_info.value.status_code == 404


# =============================================================================
# 4. MANAJEMEN PROMO (GET, POST, PUT, PATCH toggle, DELETE)
# =============================================================================


def test_daftar_promo_returns_all_promos_including_inactive(
    client, seed_users, seed_catalog, auth_headers
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.get("/api/v1/manajer/promos", headers=headers)

    # Assert
    assert response.status_code == 200
    assert len(response.json()) == 3


def test_tambah_promo_lowercased_code_is_normalized_to_uppercase(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    payload = {
        "code": "weekend20",
        "description": "Diskon akhir pekan",
        "discount_type": "percentage",
        "discount_value": 20.0,
        "min_order": 50000.0,
        "is_active": True,
    }

    # Act
    response = client.post("/api/v1/manajer/promos", json=payload, headers=headers)

    # Assert
    assert response.status_code == 201
    assert response.json()["code"] == "WEEKEND20"


def test_tambah_promo_duplicate_code_returns_400(client, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    payload = {
        "code": "disc10",
        "description": "Duplikat",
        "discount_type": "percentage",
        "discount_value": 5.0,
        "min_order": 0.0,
    }

    # Act
    response = client.post("/api/v1/manajer/promos", json=payload, headers=headers)

    # Assert
    assert response.status_code == 400
    assert response.json()["detail"] == "Kode promo sudah dipakai."


def test_ubah_promo_valid_updates_fields_and_uppercases_code(
    client, seed_users, seed_catalog, auth_headers
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    promo = seed_catalog["promos"]["percentage"]
    payload = {
        "code": "disc15new",
        "description": "Diskon 15%",
        "discount_type": "percentage",
        "discount_value": 15.0,
        "min_order": 30000.0,
        "is_active": True,
    }

    # Act
    response = client.put(f"/api/v1/manajer/promos/{promo.id}", json=payload, headers=headers)

    # Assert
    assert response.status_code == 200
    assert response.json()["code"] == "DISC15NEW"
    assert response.json()["discount_value"] == 15.0


def test_ubah_promo_duplicate_code_returns_400(client, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    promo = seed_catalog["promos"]["percentage"]
    payload = {
        "code": "POTONG15K",
        "description": "Tabrakan",
        "discount_type": "fixed",
        "discount_value": 15000.0,
        "min_order": 0.0,
    }

    # Act
    response = client.put(f"/api/v1/manajer/promos/{promo.id}", json=payload, headers=headers)

    # Assert
    assert response.status_code == 400


def test_ubah_promo_not_found_raises_404(db_session):
    # Arrange
    payload = PromoCreate(
        code="X", description="X", discount_type="fixed", discount_value=1000.0
    )

    # Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        ubah_promo(promo_id=99999, payload=payload, db=db_session)

    assert exc_info.value.status_code == 404


def test_toggle_status_promo_flips_is_active(client, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    promo = seed_catalog["promos"]["percentage"]
    assert promo.is_active is True

    # Act
    response = client.patch(f"/api/v1/manajer/promos/{promo.id}/toggle", headers=headers)

    # Assert
    assert response.status_code == 200
    assert response.json()["is_active"] is False


def test_toggle_status_promo_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        toggle_status_promo(promo_id=99999, db=db_session)

    assert exc_info.value.status_code == 404


def test_hapus_promo_existing_returns_204(client, db_session, seed_users, seed_catalog, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    promo = seed_catalog["promos"]["inactive"]

    # Act
    response = client.delete(f"/api/v1/manajer/promos/{promo.id}", headers=headers)

    # Assert
    assert response.status_code == 204
    assert db_session.query(Promo).filter_by(id=promo.id).first() is None


def test_hapus_promo_not_found_raises_404(db_session):
    # Arrange & Act & Assert
    with pytest.raises(HTTPException) as exc_info:
        hapus_promo(promo_id=99999, db=db_session)

    assert exc_info.value.status_code == 404


# =============================================================================
# 5. LAPORAN PENJUALAN & EKSPOR CSV (GET summary, GET export-csv)
# =============================================================================


@pytest.mark.parametrize(
    ("period", "expected_completed_count"),
    [
        ("harian", 1),
        ("mingguan", 2),
        ("bulanan", 3),
    ],
)
def test_get_laporan_penjualan_periods_counts_only_completed_orders_in_window(
    client, seed_users, seed_catalog, auth_headers, order_factory, period, expected_completed_count
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    now = datetime.utcnow()
    kopi = seed_catalog["menus"]["kopi"]

    order_factory(status=OrderStatus.SELESAI, menu_item=kopi, quantity=2, completed_at=now - timedelta(hours=2))
    order_factory(status=OrderStatus.SELESAI, menu_item=kopi, quantity=1, completed_at=now - timedelta(days=3))
    order_factory(status=OrderStatus.SELESAI, menu_item=kopi, quantity=1, completed_at=now - timedelta(days=15))
    # Pesanan belum selesai / dibatalkan tidak boleh masuk perhitungan (BR-13)
    order_factory(status=OrderStatus.MENUNGGU_KONFIRMASI, menu_item=kopi, quantity=5, completed_at=now)
    order_factory(status=OrderStatus.DIBATALKAN, menu_item=kopi, quantity=5, completed_at=now)

    # Act
    response = client.get(
        "/api/v1/manajer/reports/summary",
        params={"period": period},
        headers=headers,
    )

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["period"] == period
    assert data["total_orders_completed"] == expected_completed_count
    assert data["total_revenue"] > 0
    assert len(data["top_selling_items"]) == 1
    assert data["top_selling_items"][0]["item_name"] == "Kopi Aren Spesial"


def test_get_laporan_penjualan_no_completed_orders_returns_zeros(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.get("/api/v1/manajer/reports/summary", headers=headers)

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["total_orders_completed"] == 0
    assert data["total_revenue"] == 0.0
    assert data["average_order_value"] == 0.0
    assert data["top_selling_items"] == []


def test_get_laporan_penjualan_invalid_period_returns_422(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.get(
        "/api/v1/manajer/reports/summary",
        params={"period": "tahunan"},
        headers=headers,
    )

    # Assert
    assert response.status_code == 422


def test_ekspor_laporan_penjualan_csv_includes_only_completed_orders(
    client, seed_users, auth_headers, order_factory
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    completed = order_factory(
        status=OrderStatus.SELESAI,
        customer_name="Pembeli Selesai",
        completed_at=datetime.utcnow(),
    )
    order_factory(status=OrderStatus.MENUNGGU_KONFIRMASI, customer_name="Pembeli Pending")

    # Act
    response = client.get("/api/v1/manajer/reports/export-csv", headers=headers)

    # Assert
    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "laporan_penjualan_selesai.csv" in response.headers["content-disposition"]

    rows = list(csv.reader(io.StringIO(response.text)))
    assert len(rows) == 2  # Header + 1 pesanan selesai
    assert rows[1][1] == completed.order_number
    assert rows[1][2] == "Pembeli Selesai"


# =============================================================================
# 6. MANAJEMEN MEJA (GET, POST, PUT, PATCH toggle, POST reorder, DELETE)
# =============================================================================


def test_daftar_meja_manajer_returns_all_tables_including_inactive(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.get("/api/v1/manajer/tables", headers=headers)

    # Assert
    assert response.status_code == 200
    assert [t["name"] for t in response.json()] == ["Meja 1", "Meja 2", "Meja VIP"]


def test_tambah_meja_baru_valid_appends_table(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.post(
        "/api/v1/manajer/tables",
        json={"name": "  Meja Outdoor  ", "is_active": True},
        headers=headers,
    )

    # Assert
    assert response.status_code == 201
    data = response.json()
    assert data["id"] == 4
    assert data["name"] == "Meja Outdoor"
    assert data["is_active"] is True


@pytest.mark.parametrize(
    ("bad_name", "expected_snippet"),
    [
        ("   ", "tidak boleh kosong"),
        ("meja 1", "sudah ada"),
    ],
)
def test_tambah_meja_baru_invalid_or_duplicate_returns_400(
    client, seed_users, auth_headers, bad_name, expected_snippet
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.post(
        "/api/v1/manajer/tables",
        json={"name": bad_name, "is_active": True},
        headers=headers,
    )

    # Assert
    assert response.status_code == 400
    assert expected_snippet in response.json()["detail"]


def test_ubah_data_meja_valid_updates_name_and_status(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.put(
        "/api/v1/manajer/tables/1",
        json={"name": "Meja Utama 1", "is_active": False},
        headers=headers,
    )

    # Assert
    assert response.status_code == 200
    assert response.json() == {"id": 1, "name": "Meja Utama 1", "is_active": False}


@pytest.mark.parametrize(
    ("table_id", "payload", "expected_status"),
    [
        (999, {"name": "Ghost"}, 404),
        (1, {"name": "   "}, 400),
        (1, {"name": "Meja 2"}, 400),
    ],
)
def test_ubah_data_meja_error_cases_returns_expected_status(
    client, seed_users, auth_headers, table_id, payload, expected_status
):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.put(
        f"/api/v1/manajer/tables/{table_id}",
        json=payload,
        headers=headers,
    )

    # Assert
    assert response.status_code == expected_status


def test_toggle_status_ketersediaan_meja_flips_active_state(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.patch("/api/v1/manajer/tables/3/toggle", headers=headers)

    # Assert
    assert response.status_code == 200
    assert response.json()["id"] == 3
    assert response.json()["is_active"] is True


def test_toggle_status_ketersediaan_meja_not_found_returns_404(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.patch("/api/v1/manajer/tables/999/toggle", headers=headers)

    # Assert
    assert response.status_code == 404


def test_urutkan_daftar_meja_partial_and_unknown_ids_reorders_safely(client, seed_users, auth_headers):
    # Arrange: Kirim sebagian ID + 1 ID tidak dikenal; sisa meja (ID 2) harus tetap dipertahankan di akhir
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.post(
        "/api/v1/manajer/tables/reorder",
        json={"table_ids": [3, 999, 1]},
        headers=headers,
    )

    # Assert
    assert response.status_code == 200
    assert [t["id"] for t in response.json()] == [3, 1, 2]


def test_hapus_meja_kafe_existing_returns_204_and_removes_table(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    res_del = client.delete("/api/v1/manajer/tables/2", headers=headers)
    res_list = client.get("/api/v1/manajer/tables", headers=headers)

    # Assert
    assert res_del.status_code == 204
    assert [t["id"] for t in res_list.json()] == [1, 3]


def test_hapus_meja_kafe_not_found_returns_404(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])

    # Act
    response = client.delete("/api/v1/manajer/tables/999", headers=headers)

    # Assert
    assert response.status_code == 404


def test_daftar_meja_manajer_mocked_dependency_isolates_filesystem(client, seed_users, auth_headers):
    # Arrange
    headers = auth_headers(seed_users["manajer"])
    fake_tables = [{"id": 10, "name": "Mock Meja", "is_active": True}]

    with patch("app.api.v1.endpoints.manajer.get_all_tables", return_value=fake_tables) as mock_fn:
        # Act
        response = client.get("/api/v1/manajer/tables", headers=headers)

    # Assert
    assert response.status_code == 200
    assert response.json() == fake_tables
    mock_fn.assert_called_once()
