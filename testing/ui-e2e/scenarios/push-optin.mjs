export const meta = {
  id: 'push-optin',
  title: 'Notifikasi otorisasi: kartu opt-in profil',
  tags: ['pwa', 'mobile', 'authorization'],
  user: 'hadi',
  description: 'Kartu opt-in sesuai eligible dan enabled dari API mock. Read-only, tanpa izin notifikasi.',
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('hadi')
  await page.setViewportSize({ width: 375, height: 812 })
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

  const heading = page.getByRole('heading', { name: 'Notifikasi Otorisasi' })
  async function openProfile() {
    const response = page.waitForResponse((res) => new URL(res.url()).pathname === '/api/push/config' && res.ok())
    await page.goto('/profile/password')
    await response
  }

  await test.step('Eligible: kartu opt-in tampil', async () => {
    await openProfile()
    await expect(heading).toBeVisible()
  })

  await test.step('Push disabled: pesan nonaktif tampil', async () => {
    config = { enabled: false, eligible: true, public_key: null }
    await openProfile()
    await expect(heading).toBeVisible()
    await expect(page.getByText('Layanan notifikasi otorisasi sedang nonaktif.')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Aktifkan', exact: true })).toHaveCount(0)
  })

  await test.step('Tidak eligible: kartu opt-in tersembunyi', async () => {
    config = { enabled: true, eligible: false, public_key: 'mock-public-key' }
    await openProfile()
    await expect(page.getByRole('heading', { name: 'Ubah Password' })).toBeVisible()
    await expect(heading).toHaveCount(0)
  })

  await test.step('Desktop: kartu opt-in juga tersedia', async () => {
    config = { enabled: true, eligible: true, public_key: 'mock-public-key' }
    await page.setViewportSize({ width: 1280, height: 800 })
    await page.goto('/profile/password')
    await expect(page.getByRole('heading', { name: 'Ubah Password' })).toBeVisible()
    await expect(heading).toBeVisible()
  })
}
