// ============================================================
// HALAMAN : ProductsPage
// PERAN   : pelanggan
// ROUTE   : /pelanggan/products
// ============================================================

import React, { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { PelangganAPI, MenuItemData, CategoryData } from "../../api/pelanggan";
import { useCart, formatRupiah } from "../../context/CartContext";
import "./ProductsPage.css";

export default function ProductsPage({ initialType = "coffee" }: { initialType?: "coffee" | "pastry" }) {
  const { cart, addToCart } = useCart();
  const navigate = useNavigate();
  const [categories, setCategories] = useState<CategoryData[]>([]);
  const [menuItems, setMenuItems] = useState<MenuItemData[]>([]);
  const [filteredItems, setFilteredItems] = useState<MenuItemData[]>([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | string>("all");
  const [toastMessage, setToastMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  // Buat lookup nama kategori secara dinamis dari database
  const categoryMap = React.useMemo(() => {
    const map: Record<number, string> = {};
    categories.forEach((cat) => {
      map[Number(cat.id)] = cat.name;
    });
    return map;
  }, [categories]);

  useEffect(() => {
    let isMounted = true;
    async function loadData() {
      setLoading(true);
      try {
        const [cats, items] = await Promise.all([
          PelangganAPI.getCategories(),
          PelangganAPI.getMenu(),
        ]);
        if (isMounted) {
          setCategories(cats || []);
          setMenuItems(items || []);
          setFilteredItems(items || []);
        }
      } catch (err) {
        console.warn("Gagal memuat data menu/kategori dari API:", err);
      } finally {
        if (isMounted) setLoading(false);
      }
    }
    loadData();
    return () => { isMounted = false; };
  }, []);

  useEffect(() => {
    let result = menuItems;

    // 1. Filter berdasarkan kategori jika bukan "all"
    if (selectedCategoryId !== "all") {
      result = result.filter((item) => item.category_id === Number(selectedCategoryId));
    }

    // 2. Filter berdasarkan kata kunci pencarian (tetap mempertahankan filter kategori yang aktif)
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      result = result.filter(
        (item) =>
          (item.name && item.name.toLowerCase().includes(q)) ||
          (item.description && item.description.toLowerCase().includes(q))
      );
    }

    setFilteredItems(result);
  }, [searchQuery, selectedCategoryId, menuItems]);

  const handleCategoryChange = (catId: number | string) => {
    setSelectedCategoryId(catId);
    setSearchQuery("");
  };

  const handleAddToCart = (e: React.MouseEvent, item: MenuItemData) => {
    e.stopPropagation();
    const maxStock = item.stock;
    const inCart = cart.find((c) => c.menu_item_id === item.id)?.quantity || 0;
    if (maxStock !== undefined && inCart >= maxStock) {
      setToastMessage(`⚠ Stok "${item.name}" tersisa ${maxStock} porsi (sudah di keranjang).`);
      setTimeout(() => setToastMessage(null), 2500);
      return;
    }
    addToCart(item, 1);
    setToastMessage(`✓ ${item.name} berhasil ditambahkan ke keranjang!`);
    setTimeout(() => setToastMessage(null), 2200);
  };

  return (
    <div className="products-page-container">
      <div className="products-header">
        <h1 className="products-title">Menu EtaCafe</h1>
        <div className="category-tabs">
          <button
            key="all"
            type="button"
            className={selectedCategoryId === "all" ? "category-tab-btn active" : "category-tab-btn"}
            onClick={() => handleCategoryChange("all")}
          >
            Semua Menu
          </button>
          {categories.map((cat) => (
            <button
              key={cat.id}
              type="button"
              className={selectedCategoryId === cat.id ? "category-tab-btn active" : "category-tab-btn"}
              onClick={() => handleCategoryChange(cat.id)}
            >
              {cat.name}
            </button>
          ))}
        </div>
      </div>

      <div className="search-bar-row">
        <input
          type="text"
          className="search-input"
          placeholder="🔍 Cari menu kopi atau makanan..."
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
        />
        <span className="menu-count-text">
          Menampilkan <strong>{filteredItems.length}</strong> menu
        </span>
      </div>

      {loading ? (
        <div className="loading-state">
          <div className="spinner"></div>
          Mengambil menu dari database...
        </div>
      ) : filteredItems.length === 0 ? (
        <div className="empty-state">
          Tidak ada menu yang sesuai dengan kategori atau pencarian.
        </div>
      ) : (
        <div className="products-menu-list">
          {filteredItems.map((item) => {
            const catName = item.category?.name || categoryMap[item.category_id] || "Menu";
            const stockCount = item.stock ?? 20;
            const isAvailable = item.is_available && stockCount > 0;

            return (
              <div
                key={item.id}
                className="menu-card"
                onClick={() => navigate(`/pelanggan/detail/${item.id}`)}
              >
                <img
                  src={item.image_url}
                  alt={item.name}
                  className="menu-card-img"
                  onError={(e) => {
                    (e.target as HTMLImageElement).src = "https://images.unsplash.com/photo-1517701550927-30cf4ba1dba5?w=600";
                  }}
                />
                <div className="menu-card-body">
                  <div>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap", marginBottom: "4px" }}>
                      <span className="menu-card-cat-badge" style={{ marginBottom: 0 }}>{catName}</span>
                      <span
                        style={{
                          fontSize: "11px",
                          fontWeight: 700,
                          padding: "2px 8px",
                          borderRadius: "9999px",
                          backgroundColor: !isAvailable ? "#fee2e2" : stockCount <= 5 ? "#fef3c7" : "#ecfdf5",
                          color: !isAvailable ? "#991b1b" : stockCount <= 5 ? "#92400e" : "#065f46",
                        }}
                      >
                        {!isAvailable ? "Stok Habis" : `Stok: ${stockCount}`}
                      </span>
                    </div>
                    <h3 className="menu-card-name">{item.name}</h3>
                    <p className="menu-card-desc">{item.description}</p>
                  </div>
                  <div className="menu-card-footer">
                    <span className="menu-card-price">{formatRupiah(item.price)}</span>
                    {isAvailable ? (
                      <button
                        type="button"
                        className="btn-add-cart"
                        onClick={(e) => handleAddToCart(e, item)}
                      >
                        Add to Cart
                      </button>
                    ) : (
                      <span className="unavailable-tag">Habis / Tidak Tersedia</span>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {toastMessage && <div className="products-toast">{toastMessage}</div>}
    </div>
  );
}
