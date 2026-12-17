import { ACCESS_DENIED, fetchMe, gotoApp, viewKeys } from '../lib/helpers.mjs'

export const meta = {
  id: 'sidebar-navigation',
  title: 'Sidebar/domain rail sesuai role + navigasi tiap domain bersih',
  tags: ['smoke', 'rbac'],
  user: ['hadi', 'rais'],
  description: 'Domain di rail sesuai menu "view" user (/api/auth/me); tiap domain & sampel link bisa dibuka tanpa Access Denied, console error, atau HTTP 5xx.',
}

// Label domain (rail) → awalan menu key yang memilikinya + key dashboard milik domain tsb.
const DOMAINS = {
  'Keuangan': { prefix: 'finance.', extra: ['dashboard.finance', 'dashboard.consolidated', 'dashboard.overview'] },
  'Program / Penyaluran': { prefix: 'distribution.', extra: ['dashboard.distribution'] },
  'Penghimpunan': { prefix: 'fundraising.', extra: ['dashboard.collection'] },
  'HR & Kepegawaian': { prefix: 'hr.', extra: [] },
  'Administrasi & Umum': { prefix: 'generalaffair.', extra: [] },
  'Pengaturan Akses': { prefix: 'appadmin.', extra: [] },
}

export async function run({ qa, expect, test }) {
  const sample = qa.data.sidebarSampleLinks ?? 2

  for (const profile of ['hadi', 'rais']) {
    const { page } = await qa.open(profile)
    const rail = page.getByRole('navigation', { name: 'Modul aplikasi' })
    let me, visible

    await test.step(`${profile}: rail sesuai menu role`, async () => {
      await gotoApp(page, '/')
      me = await fetchMe(page)
      const keys = viewKeys(me)
      visible = (await rail.getByRole('button').evaluateAll((els) => els.map((e) => e.getAttribute('aria-label')).filter(Boolean)))
      expect(visible.length, `rail ${profile} kosong`).toBeGreaterThan(0)
      for (const [label, d] of Object.entries(DOMAINS)) {
        const entitled = [...keys].some((k) => k.startsWith(d.prefix) || d.extra.includes(k))
        if (entitled) expect(visible, `${profile} berhak atas "${label}"`).toContain(label)
        else expect(visible, `${profile} TIDAK berhak atas "${label}"`).not.toContain(label)
      }
    })

    for (const label of visible) {
      await test.step(`${profile}: domain "${label}"`, async () => {
        await rail.getByRole('button', { name: label, exact: true }).click()
        await page.waitForLoadState('networkidle', { timeout: 10000 }).catch(() => {})
        await expect(page.locator('aside')).toBeVisible()
        await expect(page.locator('main').first()).not.toContainText(ACCESS_DENIED)
        const hrefs = await page.locator('aside nav a[href^="/"]:visible').evaluateAll((as) => [...new Set(as.map((a) => a.getAttribute('href')))])
        for (const href of hrefs.slice(0, sample)) {
          await page.goto(href)
          await expect(page).not.toHaveURL(/\/login/)
          await expect(page.getByRole('navigation', { name: 'Modul aplikasi' })).toBeVisible()
          await expect(page.locator('main').first(), `link sidebar ${href} tampil tapi ditolak`).not.toContainText(ACCESS_DENIED)
          await page.waitForLoadState('networkidle', { timeout: 10000 }).catch(() => {})
        }
      })
    }
  }
}
