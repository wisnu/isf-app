import { ACCESS_DENIED } from '../lib/helpers.mjs'

export const meta = {
  id: 'dashboard-mobile',
  title: 'Dashboard di HP 375×812 tanpa scroll horizontal halaman',
  tags: ['dashboard', 'mobile', 'pwa'],
  user: 'hadi',
  description: 'Buka lima dashboard yang diizinkan, tunggu widget selesai, cek overflow dokumen dan main serta daftar Top Donatur bila tersedia. Read-only.',
}

const ROUTES = [
  '/',
  '/dashboard/consolidated',
  '/dashboard/finance',
  '/dashboard/distribution',
  '/dashboard/collection',
]

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('hadi')
  await page.setViewportSize({ width: 375, height: 812 })

  const main = page.locator('main').first()
  let checked = 0
  for (const route of ROUTES) {
    await test.step(`Dashboard ${route} di 375px`, async () => {
      await page.goto(route)
      // Tunggu router menyelesaikan guard dan dashboard terpasang di shell HP.
      await expect(page.getByRole('navigation', { name: 'Navigasi bawah' })).toBeVisible()
      await expect(main.getByRole('heading', { level: 1 })).toBeVisible()
      const url = new URL(page.url())
      if (url.pathname !== route || url.searchParams.has('denied') || ACCESS_DENIED.test(await main.innerText())) {
        test.info().annotations.push({ type: 'skip-route', description: `${route}: akses ditolak atau redirect` })
        return
      }

      await expect(main.locator('.animate-spin:visible, [aria-busy="true"]:visible')).toHaveCount(0)
      // Kanban dan tabel boleh scroll di wadahnya sendiri. Ukur hanya halaman dan main.
      await expect.poll(() => page.evaluate(() => ({
        document: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        main: document.querySelector('main').scrollWidth - document.querySelector('main').clientWidth,
      })), { message: `${route}: overflow horizontal dokumen dan main` }).toEqual({ document: 0, main: 0 })

      if (route === '/dashboard/collection') {
        const donors = main.locator('[aria-label="Top 10 Donatur"]')
        if (await donors.isVisible()) {
          await expect(donors.locator('table')).toHaveCount(0)
          const list = donors.getByRole('list', { name: 'Daftar Top 10 Donatur' })
          const emptyOrError = donors.getByText(/Belum ada penghimpunan pada periode ini|Gagal memuat top donatur/)
          await expect(list.or(emptyOrError)).toBeVisible()
        }
      }
      checked++
    })
  }
  test.skip(checked === 0, 'Tidak ada dashboard yang dapat diakses profil hadi')
}
