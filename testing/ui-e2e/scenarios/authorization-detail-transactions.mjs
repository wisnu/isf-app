// Drawer "Lihat Detail" Otorisasi untuk entity transaksi (P1 AUTHZ-DISPLAY), tanpa menulis DB:
// daftar & detail submission dicegat (page.route) dengan payload sintetis; approve/tolak diblokir.
import { gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'authorization-detail-transactions',
  title: 'Otorisasi: detail transaksi menampilkan nama hasil resolve server (data sintetis)',
  tags: ['authorization', 'smoke'],
  user: 'adm',
  description:
    'Mock daftar/detail submission untuk penghimpunan, penyaluran, transaksi_umum, transfer, uang muka, pengembalian, piutang, ' +
    'amil income/expense, hapus/ubah tanggal batch ZIS Rutin; buka drawer tiap entity dan cek label "kode — nama", total, serta tanda mismatch nama. Read-only.',
}

const L = {
  cash_account: { 'BC.001.IDR': 'Rekening Kas Besar Cabang Pusat', 'BK.002.IDR': 'Bank Mandiri Zakat' },
  account: { '100000': 'ASET', 'GBK008.001.IDR': 'Bantuan Kesehatan Insidentil', '430101': 'Pendapatan Bagi Hasil' },
  product: { '59': 'CSR Umum' },
  donor: { '1045': 'YONWARSON' },
  employee: { '150': 'titik sri hartini' },
  debtor: { '30': 'PATRA RUSDIANTO' },
  budget: { '1': '0101.1' },
  branch: { '001': 'KANTOR PUSAT' },
}
const display = { v: 1, resolved_at: '2026-12-18T10:00:00+07:00', labels: L }

const CASES = [
  {
    entity_type: 'penghimpunan', entity_label: 'Penghimpunan',
    payload: { actual_date: '2026-12-18', payment_type: 'C', payment_account_no: 'BC.001.IDR', donor_id: 1045, donor_no: 'D1045',
      donor_name: 'NAMA PALSU', product_branch_code: '001', currency_code: 'IDR', rate: 1, description: 'QA penghimpunan',
      items: [{ product_id: 59, account_no: 'GBK008.001.IDR', amount: 1500000, fund_entity: 2, description: 'infaq' }], _display: display },
    expect: ['BC.001.IDR — Rekening Kas Besar Cabang Pusat', 'CSR Umum', 'YONWARSON', 'nama input', '1.500.000'],
  },
  {
    entity_type: 'penyaluran', entity_label: 'Penyaluran',
    payload: { actual_date: '2026-12-18', payment_type: 'C', payment_account_no: 'BC.001.IDR', fund_account_no: 'GBK008.001.IDR',
      product_branch_code: '001', paid_to: 'Mustahiq A', description: 'QA penyaluran',
      items: [{ product_id: 59, account_no: 'GBK008.001.IDR', amount: 750000, fund_entity: 1, ashnaf: 'F' }], _display: display },
    expect: ['BC.001.IDR — Rekening Kas Besar Cabang Pusat', 'GBK008.001.IDR — Bantuan Kesehatan Insidentil', 'CSR Umum', '750.000'],
  },
  {
    entity_type: 'transaksi_umum', entity_label: 'Transaksi Umum',
    payload: { actual_date: '2026-12-18', description: 'QA jurnal', reference_no: 'R-1', items: [
      { item_type: 'G', account_code: '100000', account_name: 'BUKAN ASET', mutation_type: 'D', amount: 200000, description: 'debet' },
      { item_type: 'B', account_no: 'BC.001.IDR', account_name: 'Rekening Kas Besar Cabang Pusat', mutation_type: 'C', amount: 200000, description: 'kredit' },
    ], _display: display },
    expect: ['100000 — ASET', 'BC.001.IDR — Rekening Kas Besar Cabang Pusat', 'Seimbang', 'nama input'],
  },
  {
    entity_type: 'transfer_antar_rekening', entity_label: 'Transfer Antar Rekening',
    payload: { actual_date: '2026-12-18', source_account_no: 'BC.001.IDR', dest_account_no: 'BK.002.IDR', amount: 5000000,
      description: 'QA transfer', reference_no: 'T-1', items: [{ amount: 5000000 }], _display: display },
    expect: ['BC.001.IDR — Rekening Kas Besar Cabang Pusat', 'BK.002.IDR — Bank Mandiri Zakat', '5.000.000'],
  },
  {
    entity_type: 'uang_muka', entity_label: 'Uang Muka',
    payload: { actual_date: '2026-12-18', employee_id: 150, employee_name: 'titik sri hartini', cash_account_no: 'BC.001.IDR',
      amount: 2500000, description: 'QA uang muka', budget_id: 1, real_memo_id: 0, fund_entity: 4, _display: display },
    expect: ['titik sri hartini', 'BC.001.IDR — Rekening Kas Besar Cabang Pusat', '0101.1', '2.500.000'],
  },
  {
    entity_type: 'uang_muka_pengembalian', entity_label: 'Pengembalian Uang Muka',
    payload: { actual_date: '2026-12-18', ref_transaction_no: 'KK-2026-001-LAZ-0000289', ref_transaction_item_id: 55, ref_amount: 2500000,
      employee_id: 150, employee_name: 'titik sri hartini', cash_account_no: 'BC.001.IDR', amount: 2000000, fund_entity: 4, _display: display },
    expect: ['KK-2026-001-LAZ-0000289', 'titik sri hartini', '2.000.000', '2.500.000'],
  },
  {
    entity_type: 'piutang', entity_label: 'Piutang',
    payload: { debtor_id: 30, debtor_code: 'E-030', debtor_name: 'PATRA RUSDIANTO', debtor_type: 'E', actual_date: '2026-12-18',
      transaction_type: 'P', channel_type: 'C', cash_account_no: 'BC.001.IDR', amount: 1000000, fund_entity: 4,
      items: [{ amount: 1000000 }], _display: display },
    expect: ['PATRA RUSDIANTO', 'BC.001.IDR — Rekening Kas Besar Cabang Pusat', '1.000.000'],
  },
  {
    entity_type: 'amil_income', entity_label: 'Pendapatan Amil',
    payload: { actual_date: '2026-12-18', payment_type: 'B', bank_account_no: 'BK.002.IDR', rate: 1, received_from: 'Donatur',
      items: [{ account_code: '430101', account_name: 'Pendapatan Bagi Hasil', amount: 300000, currency_code: 'IDR', rate: 1, ekuivalen_amount: 300000 }],
      _display: display },
    expect: ['BK.002.IDR — Bank Mandiri Zakat', '430101 — Pendapatan Bagi Hasil', '300.000'],
  },
  {
    entity_type: 'amil_expense', entity_label: 'Beban Amil',
    // Submission lama: tanpa _display → harus tetap terbaca (kode / nama klien).
    payload: { actual_date: '2026-12-18', payment_type: 'B', bank_account_no: 'BK.002.IDR',
      items: [{ account_code: '100000', account_name: 'Beban ATK', amount: 150000, currency_code: 'IDR', rate: 1, description: 'ATK' }] },
    expect: ['BK.002.IDR', '100000 — Beban ATK', '150.000'],
  },
  // ── P2/P3 ──
  {
    entity_type: 'budget_update', entity_label: 'Ubah Anggaran',
    payload: { budget_id: 1, owner_id: 20, period_id: 3, budget_code: '0101.1', item_group: 'OPERASIONAL', item_name: 'ATK', amount: 25000000,
      _display: { ...display, labels: { ...L, budget_owner: { '20': '0101 — PENGHIMPUNAN' }, budget_period: { '3': '2026' } },
        before: { budget_code: '0101.1', item_group: 'OPERASIONAL', item_name: 'ATK', amount: 20000000, branch_code: '001' } } },
    expect: ['0101 — PENGHIMPUNAN', '2026', '25.000.000', '20.000.000'],
  },
  {
    entity_type: 'bank', entity_label: 'Rekening Bank',
    payload: { action: 'edit', account_no: 'BANK0038', account_name: 'MANDIRI OPERASIONAL BARU', bank_account_no: '1300099988811', bank_code: '001',
      branch_code: '001', currency_code: 'IDR', account_interface: '110129', opening_date: '2020-01-01', is_amil_account: false, product_id: 518,
      _display: { ...display, labels: { ...L, bank: { '001': 'Mandiri' }, product: { '518': 'Zakat Profesi' }, account: { '110129': 'MANDIRI 1300099988811 BANDUNG' } },
        before: { account_no: 'BANK0038', account_name: 'MANDIRI OPERASIONAL', bank_account_no: '1300099988811', bank_code: '001', branch_code: '001',
          currency_code: 'IDR', account_interface: '110129', product_id: 518 } } },
    expect: ['001 — Mandiri', 'MANDIRI OPERASIONAL BARU', 'Zakat Profesi'],
  },
  {
    entity_type: 'hc_zis_delete', entity_label: 'Hapus Batch ZIS Rutin',
    payload: { batch_id: 620, batch_period_desc: 'PERIODE QA HC', transaction_date: '2026-10-23', _display: { ...display, before: { batch_id: 620, batch_period_desc: 'PERIODE QA HC', transaction_date: '2026-10-23', total_rows: 7229, total_amount: 812345000, upload_date: '2026-11-18', upload_user: 'ADM', branch_code: '001' } } },
    expect: ['akan dihapus', '#620', 'PERIODE QA HC', '7229', 'Rp 812.345.000', '23-10-2026'],
    summary: ['#620', 'PERIODE QA HC', '7.229', '812.345.000'],
  },
  {
    entity_type: 'hc_zis_update_date', entity_label: 'Ubah Tanggal ZIS Rutin',
    payload: { batch_id: 620, batch_period_desc: 'PERIODE QA HC', tanggal_lama: '2026-10-23', tanggal_baru: '2026-10-31', _display: { ...display, before: { batch_id: 620, batch_period_desc: 'PERIODE QA HC', transaction_date: '2026-10-23', total_rows: 7229, total_amount: 812345000, upload_date: '2026-11-18', upload_user: 'ADM', branch_code: '001' } } },
    expect: ['#620', 'PERIODE QA HC', '23-10-2026', '31-10-2026', 'Rp 812.345.000'],
    summary: ['23-10-2026 → 31-10-2026', '7.229'],
  },
  {
    entity_type: 'entitas_tanpa_renderer', entity_label: 'Entity Generik',
    payload: { request_date: '2026-12-18', total_amount: 1250000, note: 'fallback', lines: [{ line_no: 1, amount: 1000 }], _display: display },
    expect: ['Request Date', '18-12-2026', 'Rp 1.250.000', 'Line No'],
    generic: true,
  },
]

const rows = CASES.map((c, i) => ({
  id: 990001 + i, entity_type: c.entity_type, entity_label: c.entity_label, branch_code: '001', payload: c.payload,
  status: 'PENDING', level_current: 0, level_required: 1, submitted_by: 'QAMOCK', submitted_at: '2026-12-18T09:00:00+07:00',
  approval_log: [], dispatch_error: null,
}))
const ok = (data) => ({ status: 200, contentType: 'application/json', body: JSON.stringify({ data, meta: { request_id: 'qa-mock' } }) })

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')
  await page.route('**/api/finance/monitoring/authorization/pending/**', (r) =>
    r.fulfill(ok({ rows, pagination: { page: 1, limit: 25, total: rows.length, total_pages: 1 } })))
  await page.route(/\/api\/finance\/monitoring\/authorization\/submission\/\d+(\?.*)?$/, (r) => {
    if (r.request().method() !== 'GET') return r.abort()
    const id = Number(r.request().url().match(/submission\/(\d+)/)[1])
    return r.fulfill(ok(rows.find((x) => x.id === id)))
  })
  // Pengaman: tidak pernah ada approve/tolak sungguhan dari skenario ini.
  await page.route(/\/authorization\/(submission\/\d+\/(approve|reject)|bulk)/, (r) => r.abort())

  await gotoApp(page, '/finance/monitoring/authorization')
  await test.step('kolom Total daftar', async () => {
    const total = (label) => page.locator('table.data-table tbody tr', { hasText: label }).first()
    await expect(total('Transaksi Umum')).toContainText('200.000') // sisi debit saja, bukan debit+kredit
    await expect(total('Transaksi Umum')).not.toContainText('400.000')
    await expect(total('Uang Muka')).toContainText('2.500.000')
    await expect(total('Pengembalian Uang Muka')).toContainText('2.000.000')
  })
  await test.step('kolom Ringkasan daftar (batch ZIS Rutin)', async () => {
    for (const c of CASES.filter((x) => x.summary)) {
      const row = page.locator('table.data-table tbody tr', { hasText: c.entity_label }).first()
      for (const t of c.summary) await expect(row).toContainText(t)
    }
  })
  const dialog = page.getByRole('dialog')
  for (const [i, c] of CASES.entries()) {
    await test.step(`drawer ${c.entity_type}`, async () => {
      const row = page.locator('table.data-table tbody tr', { hasText: c.entity_label }).first()
      await row.getByRole('button', { name: 'Lihat Detail' }).click()
      await expect(dialog.getByRole('heading', { name: `Submission #${rows[i].id}` })).toBeVisible()
      if (!c.generic) await expect(dialog).not.toContainText('Data Input') // bukan fallback generik
      await expect(dialog).not.toContainText('_display')
      await expect(dialog).not.toContainText('Produk #')
      for (const t of c.expect) await expect(dialog).toContainText(t)
      await page.waitForTimeout(400) // tunggu transisi fade drawer selesai
      await page.screenshot({ path: test.info().outputPath(`drawer-${c.entity_type}.png`), fullPage: false })
      await dialog.getByRole('button', { name: 'Tutup' }).click()
      await expect(dialog).toBeHidden()
    })
  }
}
