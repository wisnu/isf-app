import { fillLogin, uiLogin } from '../lib/auth.mjs'
import { fetchMe } from '../lib/helpers.mjs'

export const meta = {
  id: 'login-logout',
  title: 'Login benar, login salah menampilkan error, logout',
  tags: ['smoke', 'auth'],
  user: 'hadi',
  endsSession: true, // logout membatalkan sesi HADI → dijalankan paling akhir
  description: 'Satu percobaan login salah (hindari lockout), login benar masuk aplikasi, logout kembali ke /login.',
}

export async function run({ qa, expect, test }) {
  const c = qa.creds('hadi')
  // Pastikan profil tersedia (skip bila password tak ada) sebelum membuat sesi anonim.
  await qa.open('hadi')
  const { page, guard } = await qa.anonymous()
  guard.allow(/status of 40[13]/) // login salah memang membalas 401/403

  await test.step('login salah → pesan error, tetap di /login', async () => {
    await fillLogin(page, c.username, `salah-${Date.now()}`)
    await expect(page.locator('form').getByText(/gagal|salah|incorrect|invalid|tidak valid|terlalu banyak/i)).toBeVisible()
    await expect(page).toHaveURL(/\/login/)
  })

  await test.step('login benar → masuk aplikasi', async () => {
    await uiLogin(page, c.username, c.password, qa.cfg.timeouts.navigation)
    await expect(page).not.toHaveURL(/\/login/)
  })

  await test.step('logout → kembali ke /login', async () => {
    const me = await fetchMe(page)
    await page.locator('header').getByRole('button', { name: me.name || me.username }).click()
    await page.getByRole('menuitem', { name: 'Keluar' }).click()
    await expect(page).toHaveURL(/\/login/)
    await expect(page.getByRole('button', { name: 'Masuk', exact: true })).toBeVisible()
  })
}
