import { uiLogin } from '../lib/auth.mjs'

export const meta = {
  id: 'security-devices',
  title: 'Keamanan & Perangkat: daftar dan keluarkan sesi',
  tags: ['pwa', 'mobile', 'auth', 'write'],
  user: 'hadi',
  description: 'Dua sesi login terpisah, keluarkan perangkat kedua dan pastikan cookie-nya ditolak, lalu keluarkan sesi ini.',
}

const headers = { 'X-Requested-With': 'XMLHttpRequest' }

export async function run({ qa, expect, test }) {
  await qa.open('hadi') // Pastikan kredensial profil tersedia.
  const credentials = qa.creds('hadi')
  const { page, guard } = await qa.anonymous()
  // Sebelum login & setelah sesi dicabut, /api/auth/me memang membalas 401.
  guard.allow(/status of 401 .*\/api\/auth\/me/)
  const { page: other, guard: otherGuard } = await qa.anonymous()
  otherGuard.allow(/status of 401/)  // sesi perangkat kedua sengaja dicabut

  // Skenario ini fokus pada sesi. Tawaran opsional ditunda di dua browser uji.
  for (const browserPage of [page, other]) {
    await browserPage.addInitScript(username => {
      for (const prefix of ['isf.passkey.dismissed:', 'isf.push.dismissed:']) {
        localStorage.setItem(prefix + username, String(Date.now()))
      }
    }, credentials.username.toUpperCase())
  }

  try {
    await test.step('Login dua perangkat dan buka halaman dari menu avatar', async () => {
      await uiLogin(page, credentials.username, credentials.password, qa.cfg.timeouts.navigation)
      await uiLogin(other, credentials.username, credentials.password, qa.cfg.timeouts.navigation)
      await page.locator('header').getByRole('button', { name: /Menu akun/ }).click()
      await page.getByRole('menuitem', { name: 'Keamanan & Perangkat' }).click()
      await expect(page).toHaveURL(/\/profile\/security$/)
      await expect(page.getByText('Perangkat ini', { exact: true })).toBeVisible()
      await expect(page.getByTestId('device-row').filter({ hasText: 'Perangkat ini' })).toHaveCount(1)
    })

    await test.step('HP: keluarkan sesi browser kedua', async () => {
      const response = await other.request.get('/api/auth/sessions', { headers })
      expect(response.ok()).toBeTruthy()
      const target = (await response.json()).data.find(session => session.current)
      expect(target).toBeTruthy()

      await page.setViewportSize({ width: 375, height: 812 })
      const row = page.locator(`[data-session-id="${target.id}"]`)
      await expect(row).toBeVisible()
      await expect(page.getByRole('button', { name: 'Keluarkan semua perangkat lain' })).toBeEnabled()
      await row.getByRole('button', { name: 'Keluarkan', exact: true }).click()
      const modal = page.getByRole('dialog', { name: 'Keluarkan perangkat?' })
      await modal.getByRole('button', { name: 'Keluarkan', exact: true }).click()
      await expect(row).toHaveCount(0)
      expect((await other.request.get('/api/auth/me', { headers })).status()).toBe(401)
    })

    await test.step('Keluarkan perangkat ini dan kembali ke login', async () => {
      await page.getByTestId('device-row').filter({ hasText: 'Perangkat ini' })
        .getByRole('button', { name: 'Keluarkan', exact: true }).click()
      await page.getByRole('dialog', { name: 'Keluarkan perangkat?' })
        .getByRole('button', { name: 'Keluarkan', exact: true }).click()
      await expect(page).toHaveURL(/\/login/)
      expect((await page.request.get('/api/auth/me', { headers })).status()).toBe(401)
    })
  } finally {
    // Hanya sesi yang dibuat skenario; sesi profil bersama tetap tersedia.
    for (const browserPage of [page, other]) {
      await browserPage.request.post('/api/auth/logout', { headers }).catch(() => {})
    }
  }
}
