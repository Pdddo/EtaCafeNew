// HALAMAN : PesananBaruPage (Kasir)
// PERAN   : Kasir membuat pesanan langsung di meja kasir (Point of Sale / POS)
//           Otomatis menghitung subtotal, pajak, biaya layanan, dan mengirim pesanan ke Dapur

import React, { useState, useEffect, useMemo } from 'react';
import { KasirAPI } from '../../api/client';
import RupiahText from '../../components/common/RupiahText';
import Loading from '../../components/common/Loading';
import { useAuth } from '../../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import type { MenuItem } from '../../types';

interface CartEntry {
  menuItem: MenuItem;
  quantity: number;
  notes: string;
}

export default function PesananBaruPage() {
  const { isAuthenticated, isLoading: authLoading } = useAuth();
  const navigate = useNavigate();

  const [categories, setCategories] = useState<{ id: number; name: string }[]>([]);
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | null>(null);
  const [menuItems, setMenuItems] = useState<MenuItem[]>([]);
  const [searchKeyword, setSearchKeyword] = useState('');
  const [loading, setLoading] = useState(true);

  // Form input pemesanan
  const [customerName, setCustomerName] = useState('Pelanggan Kasir');
  const [customerPhone, setCustomerPhone] = useState('');
  const [orderType, setOrderType] = useState<'langsung' | 'qr_meja'>('langsung');
  const [tableNumber, setTableNumber] = useState('Meja 1');
  const [tables, setTables] = useState<any[]>([]);
  const [paymentMethod, setPaymentMethod] = useState<'QRIS' | 'Tunai' | 'Kartu'>('QRIS');
  const [autoConfirmToKitchen, setAutoConfirmToKitchen] = useState(true);

  // Promo / Voucher Diskon
  const [promos, setPromos] = useState<any[]>([]);
  const [selectedPromoCode, setSelectedPromoCode] = useState<string>('');

  // Cart
  const [cart, setCart] = useState<CartEntry[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Load Categories, Menu, Promos & Tables
  useEffect(() => {
    if (!isAuthenticated || authLoading) return;

    const loadData = async () => {
      setLoading(true);
      try {
        const [catData, menuData, promoData, tableData] = await Promise.all([
          KasirAPI.getCategories(),
          KasirAPI.getMenu(),
          KasirAPI.getPromos().catch(() => []),
          KasirAPI.getTables().catch(() => []),
        ]);

        if (Array.isArray(catData)) {
          setCategories(catData);
        }
        if (Array.isArray(menuData)) {
          setMenuItems(menuData);
        }
        if (Array.isArray(promoData)) {
          setPromos(promoData.filter((p: any) => p.is_active));
        }
        if (Array.isArray(tableData) && tableData.length > 0) {
          setTables(tableData);
          setTableNumber(tableData[0].name);
        }
      } catch (err: any) {
        console.error('Gagal memuat data menu/kategori:', err);
        setErrorMessage(err?.message || 'Gagal memuat data menu.');
      } finally {
        setLoading(false);
      }
    };

    loadData();
  }, [isAuthenticated, authLoading]);

  // Filter Menu
  const filteredMenu = useMemo(() => {
    return menuItems.filter((item: any) => {
      const matchCat =
        selectedCategoryId === null ||
        item.category_id === selectedCategoryId ||
        item.categoryId === selectedCategoryId;

      const matchSearch =
        !searchKeyword ||
        item.name.toLowerCase().includes(searchKeyword.toLowerCase());

      return matchCat && matchSearch;
    });
  }, [menuItems, selectedCategoryId, searchKeyword]);

  // Perhitungan Biaya & Diskon
  const subtotal = useMemo(() => {
    return cart.reduce((acc, curr) => acc + curr.menuItem.price * curr.quantity, 0);
  }, [cart]);

  const matchedPromo = useMemo(() => {
    if (!selectedPromoCode) return null;
    return promos.find(
      (p) => p.code.toUpperCase() === selectedPromoCode.toUpperCase() && p.is_active
    );
  }, [selectedPromoCode, promos]);

  const discountAmount = useMemo(() => {
    if (!matchedPromo) return 0;
    const minOrder = Number(matchedPromo.min_order || 0);
    if (subtotal < minOrder) return 0;

    if (matchedPromo.discount_type === 'percentage' || matchedPromo.discount_type === 'persentase') {
      return Math.round((subtotal * Number(matchedPromo.discount_value)) / 100);
    }
    return Math.min(Number(matchedPromo.discount_value), subtotal);
  }, [matchedPromo, subtotal]);

  const taxableAmount = Math.max(0, subtotal - discountAmount);
  const taxAmount = Math.round(taxableAmount * 0.1); // Pajak 10%
  const serviceFee = taxableAmount > 0 ? Math.round(taxableAmount * 0.05) : 0; // Biaya Layanan 5%
  const grandTotal = taxableAmount + taxAmount + serviceFee;

  // Handle Category Switch (Reset Search)
  const handleSelectCategory = (catId: number | null) => {
    setSelectedCategoryId(catId);
    setSearchKeyword('');
  };

  // Cart Actions
  const handleAddToCart = (menuItem: any) => {
    const maxStock = menuItem.stock;
    const isAvail = (menuItem.is_available ?? menuItem.isAvailable ?? true) && (maxStock === undefined || maxStock > 0);
    if (!isAvail) {
      setErrorMessage(`Menu "${menuItem.name}" sedang habis / tidak tersedia.`);
      return;
    }

    setCart((prev) => {
      const idx = prev.findIndex((c) => String(c.menuItem.id) === String(menuItem.id));
      if (idx >= 0) {
        if (maxStock !== undefined && prev[idx].quantity >= maxStock) {
          setErrorMessage(`Stok "${menuItem.name}" tersisa ${maxStock} porsi.`);
          return prev;
        }
        setErrorMessage(null);
        const updated = [...prev];
        updated[idx] = { ...updated[idx], quantity: updated[idx].quantity + 1 };
        return updated;
      } else {
        setErrorMessage(null);
        return [...prev, { menuItem, quantity: 1, notes: '' }];
      }
    });
  };

  const handleUpdateQty = (menuId: string | number, delta: number) => {
    setCart((prev) => {
      return prev
        .map((entry) => {
          if (String(entry.menuItem.id) === String(menuId)) {
            const maxStock = (entry.menuItem as any).stock;
            const nextQty = entry.quantity + delta;
            if (delta > 0 && maxStock !== undefined && nextQty > maxStock) {
              setErrorMessage(`Stok "${entry.menuItem.name}" maksimal ${maxStock} porsi.`);
              return entry;
            }
            return nextQty > 0 ? { ...entry, quantity: nextQty } : null;
          }
          return entry;
        })
        .filter(Boolean) as CartEntry[];
    });
  };

  const handleUpdateNotes = (menuId: string | number, notes: string) => {
    setCart((prev) =>
      prev.map((entry) =>
        String(entry.menuItem.id) === String(menuId) ? { ...entry, notes } : entry
      )
    );
  };

  const handleRemoveItem = (menuId: string | number) => {
    setCart((prev) => prev.filter((entry) => String(entry.menuItem.id) !== String(menuId)));
  };

  // Submit Order
  const handleCheckout = async () => {
    if (cart.length === 0) {
      setErrorMessage('Keranjang masih kosong. Pilih menu terlebih dahulu.');
      return;
    }

    if (!customerName.trim()) {
      setErrorMessage('Nama pelanggan wajib diisi.');
      return;
    }

    setSubmitting(true);
    setErrorMessage(null);

    const payload = {
      customer_name: customerName.trim(),
      customer_phone: customerPhone.trim() || undefined,
      order_type: orderType,
      table_number: orderType === 'qr_meja' ? tableNumber : 'Takeaway',
      promo_code: matchedPromo && discountAmount > 0 ? matchedPromo.code : undefined,
      payment_method: paymentMethod,
      items: cart.map((entry) => ({
        menu_item_id: Number(entry.menuItem.id),
        quantity: entry.quantity,
        notes: entry.notes.trim() || undefined,
        custom_notes: entry.notes.trim() || undefined,
      })),
    };

    try {
      // 1. Buat pesanan di backend
      const createdOrder = await KasirAPI.createOrder(payload);
      const orderId = createdOrder.id;

      // 2. Jika opsi 'Otomatis Konfirmasi' aktif: langsung konfirmasi sehingga masuk ke Dapur
      if (autoConfirmToKitchen) {
        await KasirAPI.confirmOrder(orderId);
      }

      // 3. Arahkan kasir ke struk pembayaran untuk dicetak
      if (autoConfirmToKitchen) {
        navigate(`/kasir/struk/${orderId}`);
      } else {
        navigate(`/kasir/orders/${orderId}`);
      }
    } catch (err: any) {
      console.error('Checkout gagal:', err);
      setErrorMessage(err?.message || 'Gagal membuat pesanan. Cek koneksi backend.');
      setSubmitting(false);
    }
  };

  if (!isAuthenticated) {
    return <div style={{ padding: '40px', textAlign: 'center' }}>Silakan login terlebih dahulu...</div>;
  }

  return (
    <div className="kasir-pos-wrapper" style={{ paddingBottom: '90px' }}>
      {/* Header Halaman */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
        <div>
          <h1 style={{ fontSize: '26px', fontWeight: 800, margin: 0, color: '#2c1810' }}>
            Pesanan Baru (POS Kasir)
          </h1>
          <p style={{ margin: '4px 0 0', color: '#665c54', fontSize: '14px' }}>
            Input pesanan langsung dari meja kasir, proses pembayaran dan teruskan ke dapur
          </p>
        </div>

        <button
          type="button"
          className="kasir-order-btn"
          onClick={() => navigate('/kasir/orders')}
        >
          Lihat Daftar Pesanan
        </button>
      </div>

      {/* Error Banner */}
      {errorMessage && (
        <div
          style={{
            padding: '12px 18px',
            marginBottom: '20px',
            borderRadius: '10px',
            backgroundColor: '#fee2e2',
            color: '#991b1b',
            border: '1px solid #fca5a5',
            fontSize: '14px',
            fontWeight: 600,
          }}
        >
          {errorMessage}
        </div>
      )}

      {/* Layout Grid POS: Kiri Katalog Menu | Kanan Keranjang & Kasir */}
      <div style={{ display: 'grid', gridTemplateColumns: '1.4fr 1fr', gap: '32px', alignItems: 'flex-start' }}>
        {/* ================= KOLOM KIRI: KATALOG MENU ================= */}
        <div>
          {/* Search & Kategori Bar */}
          <div style={{ background: '#fff', borderRadius: '16px', padding: '16px 20px', border: '1px solid #ebdccb', marginBottom: '20px' }}>
            <div style={{ marginBottom: '12px' }}>
              <input
                type="text"
                placeholder="🔍 Cari nama kopi atau makanan..."
                value={searchKeyword}
                onChange={(e) => setSearchKeyword(e.target.value)}
                style={{
                  width: '100%',
                  padding: '10px 16px',
                  borderRadius: '9999px',
                  border: '1px solid #d4c5b9',
                  fontSize: '14px',
                  outline: 'none',
                  backgroundColor: '#faf6f0',
                }}
              />
            </div>

            {/* Pill Kategori */}
            <div style={{ display: 'flex', gap: '8px', overflowX: 'auto', paddingBottom: '4px' }}>
              <button
                type="button"
                onClick={() => handleSelectCategory(null)}
                style={{
                  padding: '6px 14px',
                  borderRadius: '9999px',
                  border: '1px solid #2c1810',
                  backgroundColor: selectedCategoryId === null ? '#2c1810' : '#fff',
                  color: selectedCategoryId === null ? '#fff' : '#2c1810',
                  fontSize: '12px',
                  fontWeight: 600,
                  cursor: 'pointer',
                  whiteSpace: 'nowrap',
                }}
              >
                Semua
              </button>

              {categories.map((cat) => (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => handleSelectCategory(cat.id)}
                  style={{
                    padding: '6px 14px',
                    borderRadius: '9999px',
                    border: '1px solid #2c1810',
                    backgroundColor: selectedCategoryId === cat.id ? '#2c1810' : '#fff',
                    color: selectedCategoryId === cat.id ? '#fff' : '#2c1810',
                    fontSize: '12px',
                    fontWeight: 600,
                    cursor: 'pointer',
                    whiteSpace: 'nowrap',
                  }}
                >
                  {cat.name}
                </button>
              ))}
            </div>
          </div>

          {/* Grid Menu Cards */}
          {loading ? (
            <div style={{ padding: '60px 0', textAlign: 'center' }}>
              <Loading />
              <p style={{ marginTop: '12px', color: '#777' }}>Memuat katalog menu...</p>
            </div>
          ) : filteredMenu.length === 0 ? (
            <div className="kasir-empty-state">
              <p>Tidak ada menu yang sesuai dengan filter.</p>
            </div>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(200px, 1fr))', gap: '16px' }}>
              {filteredMenu.map((item: any) => {
                const img = item.image_url || item.imageUrl || 'https://images.unsplash.com/photo-1509042239860-f550ce710b93?w=400';
                const stockCount = item.stock ?? 20;
                const isAvail = (item.is_available ?? item.isAvailable ?? true) && stockCount > 0;
                return (
                  <div
                    key={item.id}
                    style={{
                      background: '#fff',
                      borderRadius: '16px',
                      overflow: 'hidden',
                      border: '1px solid #ebdccb',
                      boxShadow: '0 2px 8px rgba(44,24,16,0.04)',
                      display: 'flex',
                      flexDirection: 'column',
                      justifyContent: 'space-between',
                      transition: 'transform 0.2s',
                      opacity: isAvail ? 1 : 0.65,
                    }}
                  >
                    <div style={{ height: '110px', backgroundColor: '#e6ded5', overflow: 'hidden', position: 'relative' }}>
                      <img
                        src={img}
                        alt={item.name}
                        style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                        onError={(e: any) => {
                          e.target.src = 'https://images.unsplash.com/photo-1509042239860-f550ce710b93?w=400';
                        }}
                      />
                      <span
                        style={{
                          position: 'absolute',
                          top: '8px',
                          right: '8px',
                          fontSize: '10px',
                          fontWeight: 800,
                          padding: '2px 8px',
                          borderRadius: '9999px',
                          backgroundColor: !isAvail ? '#fee2e2' : stockCount <= 5 ? '#fef3c7' : 'rgba(255,255,255,0.92)',
                          color: !isAvail ? '#991b1b' : stockCount <= 5 ? '#92400e' : '#166534',
                        }}
                      >
                        {!isAvail ? 'Habis' : `Stok: ${stockCount}`}
                      </span>
                    </div>

                    <div style={{ padding: '12px', display: 'flex', flexDirection: 'column', flex: 1, justifyContent: 'space-between' }}>
                      <div>
                        <h4 style={{ margin: '0 0 4px 0', fontSize: '14px', fontWeight: 700, color: '#2c1810' }}>
                          {item.name}
                        </h4>
                        <div style={{ fontSize: '13px', fontWeight: 800, color: '#844c1c', marginBottom: '8px' }}>
                          <RupiahText amount={item.price} />
                        </div>
                      </div>

                      <button
                        type="button"
                        disabled={!isAvail}
                        onClick={() => handleAddToCart(item)}
                        style={{
                          width: '100%',
                          padding: '7px 0',
                          borderRadius: '8px',
                          border: 'none',
                          backgroundColor: isAvail ? '#2c1810' : '#d6d3d1',
                          color: isAvail ? '#fff' : '#78716c',
                          fontWeight: 700,
                          fontSize: '12px',
                          cursor: isAvail ? 'pointer' : 'not-allowed',
                        }}
                      >
                        {isAvail ? '+ Tambah ke Keranjang' : 'Stok Habis / Nonaktif'}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* ================= KOLOM KANAN: FORM & KERANJANG ================= */}
        <div
          style={{
            background: '#fff',
            borderRadius: '20px',
            padding: '24px',
            border: '1px solid #ebdccb',
            boxShadow: '0 8px 24px rgba(44,24,16,0.06)',
            position: 'sticky',
            top: '80px',
          }}
        >
          <h3 style={{ margin: '0 0 16px 0', fontSize: '18px', fontWeight: 800, color: '#2c1810', borderBottom: '2px solid #2c1810', paddingBottom: '10px' }}>
            Rincian Pesanan
          </h3>

          {/* Form Pemesan */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', marginBottom: '20px' }}>
            <div>
              <label style={{ fontSize: '12px', fontWeight: 700, color: '#555', display: 'block', marginBottom: '4px' }}>
                Nama Pelanggan
              </label>
              <input
                type="text"
                value={customerName}
                onChange={(e) => setCustomerName(e.target.value)}
                style={{ width: '100%', padding: '8px 12px', borderRadius: '8px', border: '1px solid #d4c5b9', fontSize: '13px' }}
                placeholder="Contoh: Budi Santoso"
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
              <div>
                <label style={{ fontSize: '12px', fontWeight: 700, color: '#555', display: 'block', marginBottom: '4px' }}>
                  Tipe Pesanan
                </label>
                <select
                  value={orderType}
                  onChange={(e: any) => setOrderType(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '8px', border: '1px solid #d4c5b9', fontSize: '13px', backgroundColor: '#fff' }}
                >
                  <option value="langsung">Takeaway / Langsung</option>
                  <option value="qr_meja">Dine In (Meja)</option>
                </select>
              </div>

              <div>
                <label style={{ fontSize: '12px', fontWeight: 700, color: '#555', display: 'block', marginBottom: '4px' }}>
                  No. Meja
                </label>
                {orderType === 'qr_meja' ? (
                  <select
                    value={tableNumber}
                    onChange={(e) => setTableNumber(e.target.value)}
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '8px', border: '1px solid #d4c5b9', fontSize: '13px', backgroundColor: '#fff' }}
                  >
                    {tables.length > 0 ? (
                      tables.map((t) => (
                        <option key={t.id} value={t.name}>
                          {t.name}
                        </option>
                      ))
                    ) : (
                      <option value="Meja 1">Meja 1</option>
                    )}
                  </select>
                ) : (
                  <input
                    type="text"
                    value="Bawa Pulang / Takeaway"
                    disabled
                    style={{ width: '100%', padding: '8px 12px', borderRadius: '8px', border: '1px solid #e0d5c8', fontSize: '13px', backgroundColor: '#f5f0ea', color: '#888' }}
                  />
                )}
              </div>
            </div>

            <div>
              <label style={{ fontSize: '12px', fontWeight: 700, color: '#555', display: 'block', marginBottom: '4px' }}>
                Metode Pembayaran
              </label>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '6px' }}>
                {(['QRIS', 'Tunai', 'Kartu'] as const).map((method) => (
                  <button
                    key={method}
                    type="button"
                    onClick={() => setPaymentMethod(method)}
                    style={{
                      padding: '8px 4px',
                      borderRadius: '8px',
                      border: `1.5px solid ${paymentMethod === method ? '#2c1810' : '#d4c5b9'}`,
                      backgroundColor: paymentMethod === method ? '#2c1810' : '#faf6f0',
                      color: paymentMethod === method ? '#fff' : '#2c1810',
                      fontSize: '12px',
                      fontWeight: 700,
                      cursor: 'pointer',
                    }}
                  >
                    {method}
                  </button>
                ))}
              </div>
            </div>
          </div>

          <hr style={{ border: 'none', borderTop: '1px solid #ebdccb', margin: '16px 0' }} />

          {/* Daftar Item Keranjang */}
          <div style={{ maxHeight: '240px', overflowY: 'auto', marginBottom: '16px', paddingRight: '4px' }}>
            {cart.length === 0 ? (
              <p style={{ textAlign: 'center', color: '#999', fontSize: '13px', padding: '24px 0' }}>
                Keranjang masih kosong. Klik "+ Tambah" pada menu di sebelah kiri.
              </p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                {cart.map((entry) => {
                  const itemTotal = entry.menuItem.price * entry.quantity;
                  return (
                    <div
                      key={entry.menuItem.id}
                      style={{
                        padding: '10px',
                        borderRadius: '10px',
                        backgroundColor: '#faf6f0',
                        border: '1px solid #ebdccb',
                        fontSize: '13px',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontWeight: 700, color: '#2c1810' }}>
                        <span>{entry.menuItem.name}</span>
                        <span><RupiahText amount={itemTotal} /></span>
                      </div>

                      {/* Controls Qty & Note */}
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: '6px' }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                          <button
                            type="button"
                            onClick={() => handleUpdateQty(entry.menuItem.id, -1)}
                            style={{ width: '24px', height: '24px', borderRadius: '4px', border: '1px solid #ccc', background: '#fff', cursor: 'pointer', fontWeight: 700 }}
                          >
                            -
                          </button>
                          <span style={{ fontWeight: 700, minWidth: '18px', textAlign: 'center' }}>
                            {entry.quantity}
                          </span>
                          <button
                            type="button"
                            onClick={() => handleUpdateQty(entry.menuItem.id, 1)}
                            style={{ width: '24px', height: '24px', borderRadius: '4px', border: '1px solid #ccc', background: '#fff', cursor: 'pointer', fontWeight: 700 }}
                          >
                            +
                          </button>
                        </div>

                        <button
                          type="button"
                          onClick={() => handleRemoveItem(entry.menuItem.id)}
                          style={{ background: 'none', border: 'none', color: '#dc2626', cursor: 'pointer', fontSize: '11px', fontWeight: 600 }}
                        >
                          Hapus
                        </button>
                      </div>

                      <input
                        type="text"
                        placeholder="Catatan khusus (misal: less sugar)..."
                        value={entry.notes}
                        onChange={(e) => handleUpdateNotes(entry.menuItem.id, e.target.value)}
                        style={{
                          width: '100%',
                          marginTop: '6px',
                          padding: '4px 8px',
                          borderRadius: '6px',
                          border: '1px solid #e0d5c8',
                          fontSize: '11px',
                          backgroundColor: '#fff',
                        }}
                      />
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <hr style={{ border: 'none', borderTop: '1px solid #ebdccb', margin: '16px 0' }} />

          {/* Pilihan Voucher / Kupon Promo */}
          <div style={{ marginBottom: '16px' }}>
            <label style={{ fontSize: '12px', fontWeight: 700, color: '#555', display: 'block', marginBottom: '4px' }}>
              Voucher / Kupon Promo
            </label>
            <select
              value={selectedPromoCode}
              onChange={(e) => setSelectedPromoCode(e.target.value)}
              style={{
                width: '100%',
                padding: '8px 12px',
                borderRadius: '8px',
                border: '1px solid #d4c5b9',
                fontSize: '13px',
                backgroundColor: '#fff',
              }}
            >
              <option value="">-- Tanpa Voucher --</option>
              {promos.map((p) => {
                const minOrder = Number(p.min_order || 0);
                const isEligible = subtotal >= minOrder;
                return (
                  <option key={p.id} value={p.code} disabled={!isEligible}>
                    {p.code} - {p.description} {!isEligible ? `(Min. Order Rp ${minOrder.toLocaleString('id-ID')})` : ''}
                  </option>
                );
              })}
            </select>
            {matchedPromo && subtotal < Number(matchedPromo.min_order || 0) && (
              <span style={{ fontSize: '11px', color: '#c0392b', display: 'block', marginTop: '4px' }}>
                ⚠️ Subtotal belum memenuhi minimal order Rp {Number(matchedPromo.min_order).toLocaleString('id-ID')}
              </span>
            )}
            {discountAmount > 0 && (
              <span style={{ fontSize: '11px', color: '#27ae60', fontWeight: 700, display: 'block', marginTop: '4px' }}>
                ✓ Kupon {matchedPromo?.code} aktif (-<RupiahText amount={discountAmount} />)
              </span>
            )}
          </div>

          {/* Rincian Total */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '13px', color: '#666', marginBottom: '16px' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>Subtotal</span>
              <span><RupiahText amount={subtotal} /></span>
            </div>
            {discountAmount > 0 && (
              <div style={{ display: 'flex', justifyContent: 'space-between', color: '#27ae60', fontWeight: 700 }}>
                <span>Diskon Kupon ({matchedPromo?.code})</span>
                <span>-<RupiahText amount={discountAmount} /></span>
              </div>
            )}
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>Pajak (10%)</span>
              <span><RupiahText amount={taxAmount} /></span>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between' }}>
              <span>Biaya Layanan (5%)</span>
              <span><RupiahText amount={serviceFee} /></span>
            </div>
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                fontSize: '16px',
                fontWeight: 800,
                color: '#2c1810',
                borderTop: '2px solid #2c1810',
                paddingTop: '10px',
                marginTop: '4px',
              }}
            >
              <span>Total Bayar</span>
              <span><RupiahText amount={grandTotal} /></span>
            </div>
          </div>

          {/* Opsi Langsung Teruskan ke Dapur */}
          <div style={{ marginBottom: '16px', fontSize: '12px' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer', color: '#2c1810', fontWeight: 600 }}>
              <input
                type="checkbox"
                checked={autoConfirmToKitchen}
                onChange={(e) => setAutoConfirmToKitchen(e.target.checked)}
              />
              Otomatis Konfirmasi Pembayaran &amp; Kirim ke Dapur
            </label>
            <span style={{ display: 'block', fontSize: '11px', color: '#777', marginLeft: '22px', marginTop: '2px' }}>
              Pesanan akan langsung diterima di Kitchen Display Dapur dan struk siap dicetak.
            </span>
          </div>

          {/* Tombol Checkout */}
          <button
            type="button"
            className="kasir-order-btn primary"
            onClick={handleCheckout}
            disabled={submitting || cart.length === 0}
            style={{
              width: '100%',
              padding: '14px',
              backgroundColor: '#15803d',
              borderColor: '#15803d',
              color: '#fff',
              fontSize: '14px',
              fontWeight: 800,
            }}
          >
            {submitting ? 'Memproses Pesanan...' : '✓ Selesaikan Pesanan & Bayar'}
          </button>
        </div>
      </div>
    </div>
  );
}
