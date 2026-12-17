import { ACCESS_DENIED, gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'dashboard-penghimpunan',
  title: 'Dashboard Penghimpunan: KPI, grafik, filter periode',
  tags: ['dashboard', 'smoke'],
  user: 'adm',
  description: 'Buka /dashboard/collection (dashboard.collection): KPI & grafik render, filter bulan/tahun mengubah data, tanpa error konsol/5xx. Spec: docs/todos/2026-12-14-002-dashboard-penghimpunan/specs.md. Profil ADM (HADI tidak punya menu ini).',
}

const KPI_LABELS = ['Realisasi Bulan Ini', 'Capaian Target Tahunan', 'Transaksi', 'Donatur Baru']

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')
  const { month, year, emptyMonth } = qa.data.dashboardCollection ?? { month: 10, year: 2026, emptyMonth: 11 }
  const kpiResp = (m, y) => page.waitForResponse((r) =>
    r.url().includes('/dashboard/kpis') && r.url().includes(`month=${m}`) && r.url().includes(`year=${y}`))
  const main = page.locator('main').first()
  const selectPeriod = async (m, y) => {
    const wait = kpiResp(m, y)
    await page.locator('#tahun').selectOption(String(y))
    await page.locator('#bulan').selectOption(String(m))
    const res = await wait
    expect(res.status(), 'GET dashboard/kpis').toBe(200)
    return (await res.json()).data
  }

  await test.step('halaman terbuka & tidak ditolak', async () => {
    await gotoApp(page, '/dashboard/collection')
    await expect(page.getByRole('heading', { name: 'Dashboard Penghimpunan ZIS' })).toBeVisible()
    await expect(main).not.toContainText(ACCESS_DENIED)
  })

  let kpi
  await test.step(`periode data dev (${month}/${year}) → KPI tampil`, async () => {
    kpi = await selectPeriod(month, year)
    for (const l of KPI_LABELS) await expect(main.getByText(l, { exact: true }).first()).toBeVisible()
    await expect(main.getByText(/Rp\s?[\d.,]+/).first()).toBeVisible()
    expect(kpi.realized.amount, `realisasi ${month}/${year} (data dev) harus > 0`).toBeGreaterThan(0)
  })
  const before = await main.innerText()

  await test.step('grafik render (canvas)', async () => {
    const canvases = main.locator('canvas')
    await expect.poll(() => canvases.count(), { message: 'canvas grafik (tren + donut)' }).toBeGreaterThanOrEqual(2)
    for (const box of await canvases.evaluateAll((cs) => cs.map((c) => [c.width, c.height]))) {
      expect(box[0] * box[1], 'canvas berukuran nol').toBeGreaterThan(0)
    }
  })

  await test.step(`filter periode berubah (${emptyMonth}/${year}) → data berubah`, async () => {
    const empty = await selectPeriod(emptyMonth, year)
    expect(empty.month).toBe(emptyMonth)
    expect(empty.realized.amount).not.toBe(kpi.realized.amount)
    await expect.poll(() => main.innerText()).not.toBe(before)
  })
}
