// Submission sintetis; semua endpoint keputusan dicegat sebelum navigasi.
export const meta = {
  id: 'authorization-mobile-detail',
  title: 'Otorisasi: detail layar penuh dan aksi satuan di HP',
  tags: ['authorization', 'mobile', 'pwa'],
  user: 'adm',
  description: 'Mock daftar/detail dan approve/reject; cek drawer desktop, layar penuh 375×812, tombol sticky, fokus dan validasi alasan. Read-only.',
}

const longText = 'QA-' + 'Panjang'.repeat(25)
const transaction = {
  actual_date: '2026-12-18', payment_type: 'C', payment_account_no: 'BC.001.IDR',
  product_branch_code: '001', description: longText,
  items: [{ product_id: 59, account_no: 'GBK008.001.IDR', amount: 750000, fund_entity: 1, ashnaf: 'F', description: longText }],
}
const cases = [
  { entity_type: 'penghimpunan', entity_label: 'Penghimpunan', payload: { ...transaction, donor_name: longText }, expected: '750.000' },
  { entity_type: 'penyaluran', entity_label: 'Penyaluran', payload: { ...transaction, paid_to: longText }, expected: '750.000' },
  { entity_type: 'coa', entity_label: 'COA', payload: { action: 'create', account_code: '100000', account_name: longText }, expected: longText },
  { entity_type: 'bank', entity_label: 'Rekening Bank', payload: { action: 'edit', account_no: 'BANK0038', account_name: longText,
    bank_account_no: '1300099988811', _display: { v: 1, before: { account_name: 'QA Bank Lama' } } }, expected: longText },
  { entity_type: 'donor_individual', entity_label: 'Donatur Individu', payload: { action: 'create', donor_name: longText, address_street: longText }, expected: longText },
  { entity_type: 'hc_zis_upload', entity_label: 'Upload ZIS Rutin', payload: { batch_period_desc: longText, tanggal_transaksi: '2026-12-18',
    namafile: 'qa.xls', items: [{ data_no: 1, employee_number: 'QA001', employee_name: longText,
      business_area_code: '001', business_area_desc: 'QA', birth_place: '', work_area_name: '', mobile_phone: '',
      birth_date: '', gender: '', marital_status: '', position: '', organization_unit: '',
      zakat_amount: 500000, infaq_amount: 0, anak_asuh_amount: 0, anak_yatim_amount: 0,
      wakaf_amount: 0, taqurma_amount: 0, total_amount: 500000 }] }, expected: '500.000' },
  { entity_type: 'entitas_tanpa_renderer', entity_label: 'Entity Generik', payload: { note: longText,
    items: [{ product_id: 59, amount: 100000, description: longText }] }, expected: longText },
]
const rows = cases.map((c, i) => ({
  id: 990101 + i, entity_type: c.entity_type, entity_label: c.entity_label, branch_code: '001', payload: c.payload,
  status: 'PENDING', level_current: 0, level_required: 1, submitted_by: 'QAMOCK', submitted_at: '2026-12-18T09:00:00+07:00',
  approval_log: [], dispatch_error: null,
}))
const ok = (data) => ({ status: 200, contentType: 'application/json', body: JSON.stringify({ data, meta: { request_id: 'qa-mock' } }) })

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')
  let activeRow = rows[0]
  const decisions = []
  await page.route('**/api/finance/monitoring/authorization/pending/**', (route) =>
    route.fulfill(ok({ rows: [activeRow], pagination: { page: 1, limit: 25, total: 1, total_pages: 1 } })))
  await page.route(/\/api\/finance\/monitoring\/authorization\/submission\/\d+(\?.*)?$/, (route) => {
    if (route.request().method() !== 'GET') return route.abort()
    const id = Number(route.request().url().match(/submission\/(\d+)/)[1])
    return route.fulfill(ok(rows.find((row) => row.id === id)))
  })
  await page.route(/\/authorization\/submission\/\d+\/(approve|reject)(?:\?.*)?$/, (route) => {
    const request = route.request()
    decisions.push({ method: request.method(), url: request.url(), body: request.postDataJSON() })
    return route.fulfill(ok({ id: activeRow.id }))
  })
  await page.route(/\/authorization\/bulk\//, (route) => route.abort())

  const dialog = page.getByRole('dialog')
  async function openDetail(index) {
    activeRow = rows[index]
    await page.goto('/finance/monitoring/authorization')
    // Satu baris mock; locator mendukung tabel desktop dan kartu HP yang menyediakan tombol detail.
    if (page.viewportSize().width >= 1024) {
      await expect(page.getByRole('columnheader', { name: 'Jenis', exact: true })).toBeVisible()
    }
    await page.getByRole('button', { name: /Lihat Detail/ }).first().click()
    await expect(dialog.getByRole('heading', { name: `Submission #${activeRow.id}` })).toBeVisible()
    await expect(dialog).toContainText(cases[index].expected)
  }

  async function checkButton(name) {
    const button = dialog.getByRole('button', { name, exact: true })
    await expect(button).toBeVisible()
    await expect(button).toBeInViewport({ ratio: 1 })
    const box = await button.boundingBox()
    expect(box.height, `tinggi tombol ${name}`).toBeGreaterThanOrEqual(44)
    return button
  }

  await test.step('Desktop 1280×800: panel normal dan lebar tetap dibatasi', async () => {
    await page.setViewportSize({ width: 1280, height: 800 })
    for (const index of [0, 2]) {
      await openDetail(index)
      const box = await dialog.boundingBox()
      expect(box.width).toBe(index === 0 ? 1248 : 672)
      expect(box.height).toBeLessThanOrEqual(720)
      await dialog.getByRole('button', { name: 'Tutup' }).click()
      await expect(dialog).toBeHidden()
    }
  })

  await page.setViewportSize({ width: 375, height: 812 })
  for (const [index, c] of cases.entries()) {
    await test.step(`HP: detail ${c.entity_type}`, async () => {
      await openDetail(index)
      const box = await dialog.boundingBox()
      expect(box).toMatchObject({ x: 0, y: 0, width: 375, height: 812 })
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
      expect(overflow, 'halaman tidak boleh scroll horizontal').toBeLessThanOrEqual(0)
      const approve = await checkButton('Otorisasi')
      const reject = await checkButton('Tolak')
      await checkButton('Tutup')
      if (index === 0) {
        await approve.click()
        await expect(dialog).toBeHidden()
        expect(decisions.at(-1)).toMatchObject({ method: 'POST', body: { notes: null } })
        expect(decisions.at(-1).url).toContain(`/submission/${activeRow.id}/approve`)
      } else if (index === 1) {
        await reject.click()
        const notes = dialog.getByPlaceholder('Alasan penolakan (wajib)')
        await expect(notes).toBeFocused()
        const confirm = await checkButton('Konfirmasi Tolak')
        await checkButton('Batal')
        await expect(confirm).toBeDisabled()
        await notes.fill('   ')
        await expect(confirm).toBeDisabled()
        await notes.fill('QA penolakan sintetis')
        await expect(confirm).toBeEnabled()
        await confirm.click()
        await expect(dialog).toBeHidden()
        expect(decisions.at(-1)).toMatchObject({ method: 'POST', body: { notes: 'QA penolakan sintetis' } })
        expect(decisions.at(-1).url).toContain(`/submission/${activeRow.id}/reject`)
      } else {
        await dialog.getByRole('button', { name: 'Tutup' }).click()
        await expect(dialog).toBeHidden()
      }
    })
  }
  expect(decisions).toHaveLength(2)
}
