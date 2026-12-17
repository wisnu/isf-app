import { ACCESS_DENIED, gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'report-no-autoload',
  title: 'Laporan tidak auto-load; data muncul setelah "Tampilkan"',
  tags: ['report'],
  user: 'adm',
  description: 'Aturan CLAUDE.md #7 pada Laporan Penghimpunan: tidak ada request data saat mount, prompt kosong tampil, Export nonaktif sampai data ada.',
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')
  const path = qa.data.reportPath ?? '/finance/reports/fund-collection'
  const dataCalls = []
  page.on('request', (r) => {
    const u = new URL(r.url())
    if (/^\/api\/.*report/i.test(u.pathname) && !/\/branches$/.test(u.pathname)) dataCalls.push(`${r.method()} ${u.pathname}`)
  })
  const exportBtn = page.getByRole('button', { name: /Export Excel/ })

  await test.step('mount: belum ada data, prompt tampil, export nonaktif', async () => {
    await gotoApp(page, path)
    await expect(page.getByRole('heading', { name: /Laporan Penghimpunan Dana/ })).toBeVisible()
    await expect(page.locator('main').first()).not.toContainText(ACCESS_DENIED)
    await expect(page.getByText('Atur filter lalu klik "Tampilkan"')).toBeVisible()
    await expect(exportBtn).toBeDisabled()
    expect(dataCalls, 'request data laporan saat mount').toEqual([])
  })

  await test.step('klik Tampilkan: data dimuat', async () => {
    const isData = (r) => { const p = new URL(r.url()).pathname; return /^\/api\/.*report/i.test(p) && !/\/branches$/.test(p) }
    const resp = page.waitForResponse((r) => r.request().method() === 'GET' && isData(r))
    await page.getByRole('button', { name: 'Tampilkan', exact: true }).click()
    expect((await resp).status()).toBeLessThan(400)
    await expect(page.getByText('Atur filter lalu klik "Tampilkan"')).toBeHidden()
  })

  await test.step('export aktif bila ada data (atau tetap nonaktif bila periode kosong)', async () => {
    const hasRows = await page.locator('main table tbody tr').count()
    if (hasRows > 0) await expect(exportBtn).toBeEnabled()
    else await expect(exportBtn).toBeDisabled()
  })
}
