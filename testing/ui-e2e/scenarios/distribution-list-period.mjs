import { ACCESS_DENIED, gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'distribution-list-period',
  title: 'Program/Penyaluran: auto-load periode 2 bulan, pagination, dan input tanggal',
  tags: ['distribution', 'list', 'smoke'],
  user: 'hadi',
  description: 'Delapan daftar memuat data otomatis dengan periode default, navigasi halaman, serta validasi tanggal Pengembalian tanpa request.',
}

const lists = [
  ['program/regular', 'regular-program'],
  ['program/non-regular', 'non-regular-program'],
  ['program/memo-regular', 'realization-memo/regular'],
  ['program/memo-non-regular', 'realization-memo/non-regular'],
  ['realization/regular', 'realization/regular'],
  ['realization/non-regular', 'realization/non-regular'],
  ['monitoring', 'monitoring-visits', true],
  ['realization-return', 'realization-return', true],
]

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('hadi')
  const main = page.locator('main').first()
  const dates = main.getByPlaceholder('DD-MM-YYYY', { exact: true })
  const next = main.getByRole('button', { name: 'Halaman berikutnya' })
  const prev = main.getByRole('button', { name: 'Halaman sebelumnya' })

  for (const [route, endpoint, requiredDates] of lists) {
    const path = `/distribution/${route}`
    const apiPath = `/api/distribution/${endpoint}`
    const isList = (request) => request.method() === 'GET' && new URL(request.url()).pathname === apiPath

    await test.step(`${path}: auto-load dan periode default`, async () => {
      // Kalender lokal browser, termasuk akhir bulan yang lebih pendek.
      const period = await page.evaluate(() => {
        const today = new Date()
        const start = new Date(today.getFullYear(), today.getMonth() - 2, 1)
        const lastDay = new Date(start.getFullYear(), start.getMonth() + 1, 0).getDate()
        start.setDate(Math.min(today.getDate(), lastDay))
        const format = (date) => {
          const day = String(date.getDate()).padStart(2, '0')
          const month = String(date.getMonth() + 1).padStart(2, '0')
          const year = date.getFullYear()
          return { display: `${day}-${month}-${year}`, iso: `${year}-${month}-${day}` }
        }
        return { from: format(start), to: format(today) }
      })
      const [response] = await Promise.all([
        page.waitForResponse((r) => isList(r.request())),
        gotoApp(page, path),
      ])
      expect(response.status(), apiPath).toBe(200)
      const params = new URL(response.url()).searchParams
      expect(params.get(requiredDates ? 'begin_date' : 'date_from')).toBe(period.from.iso)
      expect(params.get(requiredDates ? 'end_date' : 'date_to')).toBe(period.to.iso)
      const { pagination } = (await response.json()).data
      expect(pagination.page).toBe(1)
      await expect(main).not.toContainText(ACCESS_DENIED)
      await expect(dates).toHaveCount(2)
      await expect(dates.nth(0)).toHaveValue(period.from.display)
      await expect(dates.nth(1)).toHaveValue(period.to.display)
      await expect(main).not.toContainText(/Klik Tampilkan|Pilih periode lalu klik/i)
      await expect(next).toBeVisible()
      if (pagination.total_pages > 1) await expect(next).toBeEnabled()
      else await expect(next).toBeDisabled()
    })

    await test.step(`${path}: pagination`, async () => {
      if (await next.isEnabled()) {
        const [response] = await Promise.all([
          page.waitForResponse((r) => isList(r.request()) && new URL(r.url()).searchParams.get('page') === '2'),
          next.click(),
        ])
        expect(response.status(), apiPath).toBe(200)
        expect((await response.json()).data.pagination.page).toBe(2)
        await expect(prev).toBeEnabled()
      }
    })
  }

  await test.step('Pengembalian: ketik tanggal dan validasi tanggal akhir kosong', async () => {
    const listRequests = []
    const recordList = (request) => {
      if (request.method() === 'GET' && new URL(request.url()).pathname === '/api/distribution/realization-return') {
        listRequests.push(request.url())
      }
    }
    page.on('request', recordList)
    try {
      await dates.nth(0).fill('')
      await dates.nth(0).pressSequentially('01/01/2020')
      await expect(dates.nth(0)).toHaveValue('01-01-2020')
      await dates.nth(1).fill('')
      // Filter button memiliki teks Tampilkan; tombol aksi baris hanya punya aria-label.
      const show = main.getByRole('button', { name: 'Tampilkan', exact: true }).filter({ hasText: 'Tampilkan' })
      await show.click()
      await expect(dates.nth(1)).toHaveValue('')
      await expect(main.getByText('Tanggal awal dan tanggal akhir wajib diisi.', { exact: true })).toBeVisible()
      await page.waitForLoadState('networkidle')
      expect(listRequests, 'tanggal tidak lengkap tidak boleh memicu request list').toEqual([])
    } finally {
      page.off('request', recordList)
    }
  })
}
