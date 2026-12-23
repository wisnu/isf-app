import { fetchMe } from '../lib/helpers.mjs'

export const meta = {
  id: 'push-optin',
  title: 'Notifikasi otorisasi: tawaran setelah login + menu avatar',
  tags: ['pwa', 'mobile', 'authorization'],
  user: 'hadi',
  description:
    'Dialog "Aktifkan notifikasi otorisasi?" setelah login (Nanti = tidak ditawarkan lagi), menu avatar ' +
    '"Notifikasi Otorisasi", status nonaktif/tidak eligible dari API mock. Read-only: /api/push/** dicegat, tidak subscribe.',
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('hadi')
  // Chromium headless selalu melaporkan izin 'denied'; simulasikan "belum ditanya" seperti browser biasa.
  await page.addInitScript(() => {
    Object.defineProperty(Notification, 'permission', { configurable: true, get: () => 'default' })
  })
  let config = { enabled: true, eligible: true, public_key: 'mock-public-key' }

  await page.route('**/api/push/**', (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname
    const allowed = request.method() === 'GET' && path === '/api/push/config'
    return route.fulfill({
      status: allowed ? 200 : 403,
      contentType: 'application/json',
      body: JSON.stringify(allowed
        ? { data: config, meta: { request_id: 'qa-mock' } }
        : { error: { code: 'READ_ONLY', message: 'QA read-only' } }),
    })
  })

  const me = await fetchMe(page)
  const promptDialog = page.getByRole('dialog', { name: 'Aktifkan notifikasi otorisasi?' })
  const settingsDialog = page.getByRole('dialog', { name: 'Notifikasi Otorisasi' })
  const menuItem = page.getByRole('menuitem', { name: 'Notifikasi Otorisasi' })

  async function openApp(path = '/') {
    const response = page.waitForResponse((res) => new URL(res.url()).pathname === '/api/push/config')
    await page.goto(path)
    await response
  }
  async function openUserMenu() {
    await page.locator('header').getByRole('button', { name: me.name || me.username }).click()
  }
  // Tutup dropdown: Wakaf (reka, modal) menutup lewat Escape; Zakat (menu custom) lewat klik toggle.
  async function closeUserMenu(item) {
    await page.keyboard.press('Escape')
    if (await item.isVisible()) await openUserMenu()
    await expect(item).toBeHidden()
  }

  await test.step('Setelah login: dialog tawaran tampil, "Nanti" menutup dan tidak ditawarkan lagi', async () => {
    await page.goto('/')
    await page.evaluate((u) => {
      localStorage.removeItem(`isf.push.dismissed:${u}`)
      localStorage.removeItem(`isf.push.optin:${u}`)
    }, me.username)
    await openApp()
    await expect(promptDialog).toBeVisible()
    await expect(promptDialog.getByRole('button', { name: 'Aktifkan', exact: true })).toBeVisible()
    await promptDialog.getByRole('button', { name: 'Nanti', exact: true }).click()
    await expect(promptDialog).toBeHidden()
    await openApp()
    await expect(promptDialog).toHaveCount(0)
  })

  await test.step('Menu avatar: "Notifikasi Otorisasi" membuka pengaturan', async () => {
    await openUserMenu()
    await menuItem.click()
    await expect(settingsDialog).toBeVisible()
    await expect(settingsDialog.getByRole('button', { name: 'Aktifkan', exact: true })).toBeVisible()
    await expect(settingsDialog.getByRole('button', { name: 'Nanti', exact: true })).toHaveCount(0)
    await settingsDialog.getByRole('button', { name: 'Tutup' }).click()
    await expect(settingsDialog).toBeHidden()
  })

  await test.step('HP 375px: menu avatar tetap tersedia', async () => {
    await page.setViewportSize({ width: 375, height: 812 })
    await openApp()
    await openUserMenu()
    await expect(menuItem).toBeVisible()
    await closeUserMenu(menuItem)
  })

  await test.step('Push nonaktif: tanpa tawaran, pengaturan menampilkan pesan nonaktif', async () => {
    config = { enabled: false, eligible: true, public_key: null }
    await page.evaluate((u) => localStorage.removeItem(`isf.push.dismissed:${u}`), me.username)
    await openApp()
    await expect(promptDialog).toHaveCount(0)
    await openUserMenu()
    await menuItem.click()
    await expect(settingsDialog.getByText('Layanan notifikasi otorisasi sedang nonaktif.')).toBeVisible()
    await expect(settingsDialog.getByRole('button', { name: 'Aktifkan', exact: true })).toHaveCount(0)
    await settingsDialog.getByRole('button', { name: 'Tutup' }).click()
  })

  await test.step('Tidak eligible: tanpa tawaran dan tanpa menu', async () => {
    config = { enabled: true, eligible: false, public_key: 'mock-public-key' }
    await openApp()
    await expect(promptDialog).toHaveCount(0)
    await openUserMenu()
    await expect(menuItem).toHaveCount(0)
    const logout = page.getByRole('menuitem', { name: 'Keluar' })
    await expect(logout).toBeVisible()
    await closeUserMenu(logout)
  })
}
