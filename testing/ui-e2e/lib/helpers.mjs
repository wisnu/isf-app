import { expect } from '@playwright/test'

/** Buka path aplikasi & tunggu chrome (domain rail) tampil; networkidle best-effort. */
export async function gotoApp(page, route) {
  await page.goto(route)
  await expect(page.getByRole('navigation', { name: 'Modul aplikasi' })).toBeVisible()
  await page.waitForLoadState('networkidle', { timeout: 10000 }).catch(() => {})
}

/** Teks halaman tanpa chrome navigasi (area <main> bila ada). */
export const mainText = (page) => page.locator('main').first().innerText()

export const ACCESS_DENIED = /akses ditolak|access denied|tidak memiliki akses|forbidden/i

/** Profil sesi aktif dari BFF (/api/auth/me) — header X-Requested-With wajib (S10). */
export async function fetchMe(page) {
  const res = await page.request.get('/api/auth/me', { headers: { 'X-Requested-With': 'XMLHttpRequest' } })
  expect(res.ok(), `GET /api/auth/me → ${res.status()}`).toBeTruthy()
  return (await res.json()).data.user
}

/** Menu key yang punya aksi "view" untuk user. */
export const viewKeys = (me) => new Set((me.menus ?? []).filter((m) => m.actions?.includes('view')).map((m) => m.menu_key))
