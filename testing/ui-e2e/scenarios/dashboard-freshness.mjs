import { ACCESS_DENIED, fetchMe, gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'dashboard-freshness',
  title: 'Dashboard: cache memori, revalidasi, data segar dan logout',
  tags: ['dashboard', 'pwa'],
  user: 'hadi',
  endsSession: true,
  description: 'Overview: data langsung tampil saat kembali, revalidasi saat stale, cache kosong setelah logout/login, tanpa response API di Cache Storage. Read-only.',
}

const ENDPOINTS = [
  '/api/finance/dashboard/finance/kpis',
  '/api/finance/dashboard/finance/trend',
  '/api/finance/dashboard/finance/asnaf',
  '/api/finance/dashboard/finance/budget',
  '/api/fundraising/dashboard/hc-status',
]

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('hadi')
  await page.setViewportSize({ width: 1280, height: 800 })
  const main = page.locator('main').first()
  const label = main.getByText(/^Diperbarui /)
  const counts = new Map(ENDPOINTS.map(path => [path, 0]))

  await page.route(/\/api\/(?:finance\/dashboard\/finance\/|fundraising\/dashboard\/hc-status)/, async route => {
    const path = new URL(route.request().url()).pathname
    if (route.request().method() === 'GET' && counts.has(path)) {
      counts.set(path, counts.get(path) + 1)
    }
    await route.continue()
  })

  async function expectReload(before) {
    await expect.poll(() => ENDPOINTS.every(path => counts.get(path) > before.get(path)),
      { message: 'semua widget mengirim request dashboard' }).toBe(true)
    await expect(label).toBeVisible()
    await expect(label.locator('.animate-spin')).toHaveCount(0)
    await expect(main.getByText(/^Memuat(?:\s|\.|$)/)).toHaveCount(0)
  }

  async function openUserMenu(me) {
    await page.locator('header').getByRole('button', { name: me.name || me.username }).click()
  }

  // Record even short-lived loading states without delaying or mocking network requests.
  async function observeDashboard() {
    await page.evaluate(() => {
      window.dashboardFreshnessObserver?.disconnect()
      const state = { loader: false, cachedWhileRefreshing: false }
      window.dashboardFreshnessObservation = state
      const scan = () => {
        const main = document.querySelector('main')
        if (!main || main.querySelector('h1')?.textContent?.trim() !== 'Dashboard') return
        const loader = /Memuat(?:\s|\.|$)/.test(main.innerText)
        const label = [...main.querySelectorAll('[aria-live="polite"]')]
          .find(el => el.textContent?.includes('Diperbarui'))
        state.loader ||= loader
        state.cachedWhileRefreshing ||= !!label?.querySelector('.animate-spin') && !loader
      }
      const observer = new MutationObserver(scan)
      observer.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true })
      window.dashboardFreshnessObserver = observer
      scan()
    })
  }

  async function observation() {
    return page.evaluate(() => window.dashboardFreshnessObservation)
  }

  await test.step('dashboard awal: label tampil setelah semua widget dimuat', async () => {
    const before = new Map(counts)
    await gotoApp(page, '/')
    await expect(main.getByRole('heading', { name: 'Dashboard', exact: true })).toBeVisible()
    await expect(main).not.toContainText(ACCESS_DENIED)
    await expectReload(before)
    await expect(label).toHaveText(/^Diperbarui (?:\d{2}-\d{2}-\d{4} )?\d{2}:\d{2}$/)
  })

  const me = await fetchMe(page)
  await test.step('navigasi SPA kembali ke dashboard: cache tampil selama revalidasi', async () => {
    await openUserMenu(me)
    await page.getByRole('menuitem', { name: 'Ubah Password' }).click()
    await expect(page).toHaveURL(/\/profile\/password$/)
    await expect(label).toHaveCount(0)
    const before = new Map(counts)
    await observeDashboard()
    await page.goBack()
    await expect(main.getByRole('heading', { name: 'Dashboard', exact: true })).toBeVisible()
    await expectReload(before)
    expect(await observation(), 'data tampil tanpa loader saat request revalidasi').toEqual({
      loader: false,
      cachedWhileRefreshing: true,
    })
  })

  await test.step('kembali visible setelah lebih dari lima menit: semua widget dimuat ulang', async () => {
    const before = new Map(counts)
    await page.clock.setFixedTime(new Date(Date.now() + 6 * 60 * 1000))
    await page.evaluate(() => {
      Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'visible' })
      document.dispatchEvent(new Event('visibilitychange'))
    })
    await expectReload(before)
    await page.evaluate(() => { delete document.visibilityState })
    await page.clock.setFixedTime(new Date())
  })

  await test.step('logout lalu login dalam dokumen yang sama: loader muncul kembali', async () => {
    await openUserMenu(me)
    await page.getByRole('menuitem', { name: 'Keluar' }).click()
    await expect(page).toHaveURL(/\/login/)
    await expect(page.getByRole('button', { name: 'Masuk', exact: true })).toBeVisible()
    const before = new Map(counts)
    await observeDashboard()
    const credentials = qa.creds('hadi')
    // Isi form langsung supaya Pinia tetap berada dalam dokumen yang sama.
    await page.getByLabel('Username').fill(credentials.username)
    await page.getByLabel('Password', { exact: true }).fill(credentials.password)
    await page.getByRole('button', { name: 'Masuk', exact: true }).click()
    await expect(main.getByRole('heading', { name: 'Dashboard', exact: true })).toBeVisible()
    await expectReload(before)
    expect(await observation(), 'cache harus kosong setelah sesi berakhir').toEqual({
      loader: true,
      cachedWhileRefreshing: false,
    })
  })

  await test.step('Cache Storage bebas entri API', async () => {
    const apiEntries = await page.evaluate(async () => {
      if (!('caches' in window)) return []
      const urls = []
      for (const name of await caches.keys()) {
        const cache = await caches.open(name)
        for (const request of await cache.keys()) {
          if (new URL(request.url).pathname.startsWith('/api/')) urls.push(request.url)
        }
      }
      return urls
    })
    expect(apiEntries).toEqual([])
  })
}
