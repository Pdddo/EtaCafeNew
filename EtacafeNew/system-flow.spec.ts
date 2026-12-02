import { test, expect, Page } from '@playwright/test';

/**
 * Helper login menggunakan form LoginPage (#login-email, #login-password).
 * Kredensial default sesuai seed data di backend/init_db.py.
 */
async function loginAs(page: Page, email: string, password: string, expectedUrlPart: string) {
  await page.goto('/login');
  await page.locator('#login-email').fill(email);
  await page.locator('#login-password').fill(password);
  await page.locator('button[type="submit"]').click();
  await expect(page).toHaveURL(new RegExp(expectedUrlPart), { timeout: 15000 });
}

test.describe.serial('System Testing E2E per Role - EtaCafe', () => {
  let sharedOrderNumber = '';

  test('1. Role Pelanggan: Login, tambah menu ke keranjang, dan checkout', async ({ page }) => {
    await loginAs(page, 'kevin@etacafe.com', 'rahasia123', '/pelanggan/home');
    await page.goto('/pelanggan/products');

    const addToCartBtn = page.locator('.btn-add-cart').first();
    await expect(addToCartBtn).toBeVisible({ timeout: 10000 });
    await addToCartBtn.click();

    await page.goto('/pelanggan/cart');
    const payNowBtn = page.locator('.btn-pay-now');
    await expect(payNowBtn).toBeEnabled({ timeout: 10000 });
    await payNowBtn.click();

    await expect(page).toHaveURL(/\/pelanggan\/success/, { timeout: 15000 });
    await expect(page.getByText('Pesanan Berhasil Dikirim ke Kasir!')).toBeVisible();

    const ticketText = await page.locator('strong', { hasText: /^#RF-/ }).first().innerText();
    sharedOrderNumber = ticketText.replace('#', '').trim();
    expect(sharedOrderNumber).toMatch(/^RF-/);
  });

  test('2. Role Kasir: Konfirmasi pesanan masuk dari pelanggan', async ({ page }) => {
    expect(sharedOrderNumber).toMatch(/^RF-/);
    await loginAs(page, 'kasir@etacafe.com', 'rahasia123', '/kasir/dashboard');
    await page.goto('/kasir/orders');

    const orderRow = page.locator('tr', { hasText: sharedOrderNumber });
    await expect(orderRow).toBeVisible({ timeout: 10000 });
    await orderRow.getByRole('button', { name: 'Konfirmasi', exact: true }).click();

    await expect(page.getByText(/berhasil dikonfirmasi/i)).toBeVisible({ timeout: 10000 });
  });

  test('3. Role Dapur: Proses pesanan hingga selesai disajikan', async ({ page }) => {
    await loginAs(page, 'dapur@etacafe.com', 'rahasia123', '/dapur/dashboard');
    await page.goto('/dapur/antrian');

    const prosesBtn = page.locator('.dapur-card').first().getByRole('button', { name: 'Proses', exact: true });
    await expect(prosesBtn).toBeVisible({ timeout: 10000 });
    await prosesBtn.click();

    const selesaiBtn = page.locator('.dapur-card').first().getByRole('button', { name: 'Selesai', exact: true });
    await expect(selesaiBtn).toBeVisible({ timeout: 10000 });
    await selesaiBtn.click();

    await expect(page.getByText(/SELESAI siap disajikan/i)).toBeVisible({ timeout: 10000 });
  });

  test('4. Role Pelanggan & Manajer: Cek riwayat selesai dan halaman laporan', async ({ page }) => {
    // Pelanggan cek status akhir di riwayat
    await loginAs(page, 'kevin@etacafe.com', 'rahasia123', '/pelanggan/home');
    await page.goto('/pelanggan/riwayat');
    await expect(page.getByText(sharedOrderNumber)).toBeVisible({ timeout: 10000 });
    await expect(page.getByText('Selesai').first()).toBeVisible();

    // Manajer cek halaman laporan penjualan (context baru agar sesi bersih)
    await page.evaluate(() => localStorage.clear());
    await loginAs(page, 'manajer@etacafe.com', 'rahasia123', '/manajer/dashboard');
    await page.goto('/manajer/laporan');
    await expect(page.locator('button:has-text("Export CSV")')).toBeVisible({ timeout: 10000 });
  });

  test('5. Validasi RBAC: Pelanggan ditolak mengakses halaman Manajer dan Kasir', async ({ page }) => {
    await loginAs(page, 'kevin@etacafe.com', 'rahasia123', '/pelanggan/home');

    await page.goto('/manajer/dashboard');
    await expect(page).not.toHaveURL(/\/manajer\/dashboard/);

    await page.goto('/kasir/orders');
    await expect(page).not.toHaveURL(/\/kasir\/orders/);
  });
});
