"""Konfigurasi global dan fixture bersama untuk unit test endpoint backend EtaCafe."""

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

# Pastikan direktori backend berada di sys.path sebelum import app.*
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# Wajib diset sebelum import app.main agar engine default memakai SQLite in-memory
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from app.core import tables_manager  # noqa: E402
from app.core.security import create_access_token, get_password_hash  # noqa: E402
from app.db.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.models import (  # noqa: E402
    Category,
    MenuItem,
    Order,
    OrderItem,
    OrderStatus,
    OrderType,
    Promo,
    User,
)


@pytest.fixture
def db_engine():
    """Engine SQLite in-memory terisolasi per test menggunakan StaticPool."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture
def db_session(db_engine) -> Session:
    """Session SQLAlchemy terisolasi untuk setiap test."""
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def isolated_tables_file(tmp_path):
    """
    Mengisolasi penyimpanan meja (tables.json) ke direktori sementara tmp_path
    agar test tidak pernah memodifikasi file backend/app/data/tables.json asli.
    """
    tables_file = tmp_path / "tables.json"
    initial_tables = [
        {"id": 1, "name": "Meja 1", "is_active": True},
        {"id": 2, "name": "Meja 2", "is_active": True},
        {"id": 3, "name": "Meja VIP", "is_active": False},
    ]
    tables_file.write_text(json.dumps(initial_tables, indent=2), encoding="utf-8")

    with (
        patch.object(tables_manager, "DATA_DIR", tmp_path),
        patch.object(tables_manager, "TABLES_FILE", tables_file),
    ):
        yield tables_file


@pytest.fixture
def client(db_session: Session, isolated_tables_file):
    """FastAPI TestClient dengan dependency get_db di-override ke SQLite in-memory."""

    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers() -> Callable[[User], Dict[str, str]]:
    """Helper fixture untuk membentuk header Authorization Bearer JWT dari objek User."""

    def _make_headers(user: User) -> Dict[str, str]:
        token = create_access_token(data={"sub": user.email_or_phone, "role": user.role})
        return {"Authorization": f"Bearer {token}"}

    return _make_headers


@pytest.fixture(scope="session")
def default_password_hash() -> str:
    """Menghitung hash bcrypt default sekali per sesi pytest agar eksekusi suite tetap cepat."""
    return get_password_hash("rahasia123")


@pytest.fixture
def seed_users(db_session: Session, default_password_hash: str) -> Dict[str, User]:
    """Menyediakan akun untuk seluruh role (pelanggan, pelanggan2, kasir, dapur, manajer)."""
    password_hash = default_password_hash
    users = {
        "pelanggan": User(
            name="Budi Pelanggan",
            email_or_phone="pelanggan@etacafe.com",
            hashed_password=password_hash,
            role="pelanggan",
        ),
        "pelanggan2": User(
            name="Siti Pelanggan",
            email_or_phone="pelanggan2@etacafe.com",
            hashed_password=password_hash,
            role="pelanggan",
        ),
        "kasir": User(
            name="Ahmad Kasir",
            email_or_phone="kasir@etacafe.com",
            hashed_password=password_hash,
            role="kasir",
        ),
        "dapur": User(
            name="Hilmy Dapur",
            email_or_phone="dapur@etacafe.com",
            hashed_password=password_hash,
            role="dapur",
        ),
        "manajer": User(
            name="Agung Manajer",
            email_or_phone="manajer@etacafe.com",
            hashed_password=password_hash,
            role="manajer",
        ),
    }
    db_session.add_all(users.values())
    db_session.commit()
    for user in users.values():
        db_session.refresh(user)
    return users


@pytest.fixture
def seed_catalog(db_session: Session) -> Dict[str, object]:
    """Menyediakan data kategori, item menu (tersedia & habis), serta promo aktif/nonaktif."""
    cat_kopi = Category(name="Kopi & Minuman", slug="kopi-minuman")
    cat_makanan = Category(name="Makanan Utama", slug="makanan-utama")
    cat_kosong = Category(name="Kategori Kosong", slug="kategori-kosong")
    db_session.add_all([cat_kopi, cat_makanan, cat_kosong])
    db_session.commit()

    menu_kopi = MenuItem(
        name="Kopi Aren Spesial",
        category_id=cat_kopi.id,
        price=20000.0,
        description="Kopi susu gula aren",
        image_url="https://example.com/kopi.jpg",
        stock=10,
        is_available=True,
    )
    menu_nasi = MenuItem(
        name="Nasi Goreng Spesial",
        category_id=cat_makanan.id,
        price=30000.0,
        description="Nasi goreng rempah",
        image_url="https://example.com/nasgor.jpg",
        stock=2,
        is_available=True,
    )
    menu_habis = MenuItem(
        name="Sop Iga Habis",
        category_id=cat_makanan.id,
        price=48000.0,
        description="Sedang habis",
        image_url="https://example.com/sop.jpg",
        stock=0,
        is_available=False,
    )
    db_session.add_all([menu_kopi, menu_nasi, menu_habis])
    db_session.commit()

    promo_pct = Promo(
        code="DISC10",
        description="Diskon 10% min 40k",
        discount_type="percentage",
        discount_value=10.0,
        min_order=40000.0,
        is_active=True,
    )
    promo_fixed = Promo(
        code="POTONG15K",
        description="Potongan 15k min 50k",
        discount_type="fixed",
        discount_value=15000.0,
        min_order=50000.0,
        is_active=True,
    )
    promo_inactive = Promo(
        code="NONAKTIF",
        description="Promo tidak aktif",
        discount_type="fixed",
        discount_value=10000.0,
        min_order=0.0,
        is_active=False,
    )
    db_session.add_all([promo_pct, promo_fixed, promo_inactive])
    db_session.commit()

    for obj in (cat_kopi, cat_makanan, cat_kosong, menu_kopi, menu_nasi, menu_habis, promo_pct, promo_fixed, promo_inactive):
        db_session.refresh(obj)

    return {
        "categories": {
            "kopi": cat_kopi,
            "makanan": cat_makanan,
            "kosong": cat_kosong,
        },
        "menus": {
            "kopi": menu_kopi,
            "nasi": menu_nasi,
            "habis": menu_habis,
        },
        "promos": {
            "percentage": promo_pct,
            "fixed": promo_fixed,
            "inactive": promo_inactive,
        },
    }


@pytest.fixture
def order_factory(db_session: Session):
    """Factory fixture untuk membuat objek Order + OrderItem dengan status fleksibel."""
    counter = {"seq": 0}

    def _create_order(
        *,
        status: str = OrderStatus.MENUNGGU_KONFIRMASI,
        customer_id: Optional[int] = None,
        customer_name: str = "Pelanggan Uji",
        customer_phone: Optional[str] = "081234567890",
        order_type: str = OrderType.LANGSUNG,
        table_number: Optional[str] = None,
        menu_item: Optional[MenuItem] = None,
        quantity: int = 1,
        notes: Optional[str] = None,
        subtotal: Optional[float] = None,
        discount_amount: float = 0.0,
        promo_code: Optional[str] = None,
        created_at: Optional[datetime] = None,
        confirmed_at: Optional[datetime] = None,
        processing_at: Optional[datetime] = None,
        completed_at: Optional[datetime] = None,
        cancelled_at: Optional[datetime] = None,
    ) -> Order:
        counter["seq"] += 1
        seq = counter["seq"]
        now = created_at or datetime.utcnow()

        items: List[OrderItem] = []
        if menu_item is not None:
            item_sub = menu_item.price * quantity
            items.append(
                OrderItem(
                    menu_item_id=menu_item.id,
                    item_name=menu_item.name,
                    price=menu_item.price,
                    quantity=quantity,
                    notes=notes,
                    subtotal=item_sub,
                )
            )
            computed_subtotal = item_sub if subtotal is None else subtotal
        else:
            computed_subtotal = 20000.0 if subtotal is None else subtotal

        taxable = max(0.0, computed_subtotal - discount_amount)
        tax_amount = round(taxable * 0.10, 2)
        service_fee = round(taxable * 0.05, 2)
        total_amount = round(taxable + tax_amount + service_fee, 2)

        order = Order(
            order_number=f"RF-TEST-{seq:04d}",
            customer_id=customer_id,
            customer_name=customer_name,
            customer_phone=customer_phone,
            order_type=order_type,
            table_number=table_number,
            subtotal=computed_subtotal,
            discount_amount=discount_amount,
            promo_code=promo_code,
            tax_amount=tax_amount,
            service_fee=service_fee,
            total_amount=total_amount,
            payment_method="QRIS",
            payment_status="Berhasil (Simulasi)",
            status=status,
            created_at=now,
            confirmed_at=confirmed_at,
            processing_at=processing_at,
            completed_at=completed_at,
            cancelled_at=cancelled_at,
            items=items,
        )
        db_session.add(order)
        db_session.commit()
        db_session.refresh(order)
        return order

    return _create_order
