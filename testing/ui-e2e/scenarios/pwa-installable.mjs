import { gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'pwa-installable',
  title: 'PWA: manifest + service worker aktif, Cache Storage tanpa response /api',
  tags: ['pwa'],
  user: ['hadi'],
  description:
    'Hanya untuk build produksi (vite build/preview atau image nginx) — dev server Vite tidak memasang SW, skenario di-skip. ' +
    'Cek manifest valid, SW mengontrol halaman, dan invariant I1/I2: tidak ada URL /api di Cache Storage setelah membuka dashboard & otorisasi. Read-only.',
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('hadi')
  await gotoApp(page, '/')

  const manifestHref = await page.locator('link[rel="manifest"]').getAttribute('href').catch(() => null)
  test.skip(!manifestHref, 'tidak ada <link rel="manifest"> — kemungkinan dev server Vite (SW nonaktif)')

  await test.step('Manifest valid', async () => {
    const manifest = await page.evaluate(async (href) => (await fetch(href)).json(), manifestHref)
    expect(manifest.display).toBe('standalone')
    expect(manifest.start_url).toBe('/')
    expect(manifest.name).toMatch(/^Portal (Zakat|Wakaf)/)
    const sizes = manifest.icons.map((i) => i.sizes)
    expect(sizes).toEqual(expect.arrayContaining(['192x192', '512x512']))
    expect(manifest.icons.some((i) => i.purpose === 'maskable')).toBe(true)
  })

  await test.step('Service worker aktif dan mengontrol halaman', async () => {
    await page.waitForFunction(async () => Boolean(await navigator.serviceWorker.getRegistration()), null, { timeout: 15000 })
    await page.evaluate(() => navigator.serviceWorker.ready)
    await page.reload()
    expect(await page.evaluate(() => Boolean(navigator.serviceWorker.controller))).toBe(true)
  })

  await test.step('Cache Storage tanpa response /api (I1/I2)', async () => {
    await gotoApp(page, '/')
    await gotoApp(page, '/finance/monitoring/authorization')
    await page.waitForLoadState('networkidle')
    const cached = await page.evaluate(async () => {
      const urls = []
      for (const name of await caches.keys()) {
        const cache = await caches.open(name)
        for (const req of await cache.keys()) urls.push(new URL(req.url).pathname)
      }
      return urls
    })
    expect(cached.length, 'precache app shell harus terisi').toBeGreaterThan(0)
    expect(cached.filter((p) => p.startsWith('/api')), 'tidak boleh ada /api di cache').toEqual([])
  })

  await test.step('Request /api tidak dilayani service worker', async () => {
    const [res] = await Promise.all([
      page.waitForResponse((r) => new URL(r.url()).pathname.startsWith('/api/')),
      page.reload(),
    ])
    expect(res.fromServiceWorker()).toBe(false)
  })
}
