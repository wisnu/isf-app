import { uiLogin } from '../lib/auth.mjs'
import { fetchMe } from '../lib/helpers.mjs'

export const meta = {
  id: 'passkey-login',
  title: 'Daftar passkey dan login dengan virtual authenticator',
  tags: ['pwa', 'auth', 'write'],
  user: 'hadi',
  description: 'Chromium CDP: tawaran setelah login, daftar passkey, logout, login passkey, lalu hapus passkey uji.',
}

const headers = { 'X-Requested-With': 'XMLHttpRequest' }

export async function run({ qa, expect, test }) {
  test.skip(qa.cfg.browser !== 'chromium', 'Virtual authenticator CDP membutuhkan Chromium')
  const { page: cleanupPage } = await qa.open('hadi')
  const { page, guard } = await qa.anonymous()
  // Sebelum login & setelah sesi dicabut, /api/auth/me memang membalas 401.
  guard.allow(/status of 401 .*\/api\/auth\/me/)
  const credentials = qa.creds('hadi')
  const name = `QA passkey ${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('WebAuthn.enable')
  const { authenticatorId } = await cdp.send('WebAuthn.addVirtualAuthenticator', {
    options: {
      protocol: 'ctap2',
      transport: 'internal',
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
    },
  })

  // Jangan memunculkan tawaran push setelah registrasi selesai di skenario ini.
  await page.addInitScript(username => {
    localStorage.setItem('isf.push.dismissed:' + username, String(Date.now()))
  }, credentials.username.toUpperCase())

  try {
    await test.step('Login password dan daftarkan passkey melalui tawaran', async () => {
      await uiLogin(page, credentials.username, credentials.password, qa.cfg.timeouts.navigation)
      const offer = page.getByRole('dialog', { name: 'Masuk lebih cepat dengan sidik jari / wajah?' })
      await expect(offer).toBeVisible()
      await expect(page.getByRole('dialog', { name: 'Aktifkan notifikasi otorisasi?' })).toHaveCount(0)
      await offer.getByLabel('Nama passkey (opsional)').fill(name)
      await offer.getByRole('button', { name: 'Tambah passkey' }).click()
      await expect(offer).toBeHidden({ timeout: 20000 })
      await page.locator('header').getByRole('button', { name: /Menu akun/ }).click()
      await page.getByRole('menuitem', { name: 'Keamanan & Perangkat' }).click()
      await expect(page.getByTestId('passkey-row').filter({ hasText: name })).toBeVisible()
    })

    await test.step('Logout dan masuk lagi hanya dengan passkey', async () => {
      await page.locator('header').getByRole('button', { name: /Menu akun/ }).click()
      await page.getByRole('menuitem', { name: 'Keluar' }).click()
      await expect(page).toHaveURL(/\/login/)
      await page.getByRole('button', { name: 'Masuk dengan passkey' }).click()
      await expect(page).not.toHaveURL(/\/login/, { timeout: 20000 })
      expect((await fetchMe(page)).username.toUpperCase()).toBe(credentials.username.toUpperCase())
      await expect(page.getByRole('dialog', { name: 'Masuk lebih cepat dengan sidik jari / wajah?' })).toHaveCount(0)
    })

    await test.step('Hapus passkey uji melalui halaman keamanan', async () => {
      await page.locator('header').getByRole('button', { name: /Menu akun/ }).click()
      await page.getByRole('menuitem', { name: 'Keamanan & Perangkat' }).click()
      const row = page.getByTestId('passkey-row').filter({ hasText: name })
      await row.getByRole('button', { name: 'Hapus' }).click()
      await page.getByRole('dialog', { name: 'Hapus passkey?' }).getByRole('button', { name: 'Hapus' }).click()
      await expect(row).toHaveCount(0)
    })
  } finally {
    try {
      // Fallback bila tes gagal sebelum penghapusan UI, termasuk setelah logout.
      const response = await cleanupPage.request.get('/api/auth/passkeys', { headers })
      expect(response.ok(), 'Daftar passkey untuk cleanup').toBeTruthy()
      for (const item of (await response.json()).data.filter(item => item.name === name)) {
        const deleted = await cleanupPage.request.delete(`/api/auth/passkeys/${item.id}`, { headers })
        expect(deleted.ok(), 'Cleanup passkey uji').toBeTruthy()
      }
    } finally {
      await page.request.post('/api/auth/logout', { headers }).catch(() => {})
      await cdp.send('WebAuthn.removeVirtualAuthenticator', { authenticatorId })
      await cdp.send('WebAuthn.disable')
      await cdp.detach()
    }
  }
}
