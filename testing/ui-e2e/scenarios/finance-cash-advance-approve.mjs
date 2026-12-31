import { gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'finance-cash-advance-approve',
  title: 'Uang Muka karyawan: input (ADM) → otorisasi (ADMALLTEST) → AUTHORIZED',
  tags: ['cash-advance', 'authorization', 'write'],
  user: ['adm', 'admall'],
  description:
    'ADM mengisi Penyerahan Uang Muka Rp 10.000 (karyawan & rekening kas = opsi pertama, atau env CA_EMPLOYEE_QUERY) → PENDING; ' +
    'ADMALLTEST meng-otorisasi di menu Otorisasi → tunggu AUTHORIZED. MEMPOSTING transaksi + jurnal di DB dev (tidak dibatalkan).',
}

const AMOUNT = '10000'
const NOTE = 'QA E2E UANG MUKA'
const XHR = { 'X-Requested-With': 'XMLHttpRequest' }

// Filter jenis di halaman Otorisasi tidak memuat "uang_muka": cari baris tanpa filter (terbaru di atas).
async function openDrawer(page, expect, id) {
  await gotoApp(page, '/finance/monitoring/authorization')
  const rows = page.locator('table.data-table tbody tr', { has: page.getByRole('button', { name: 'Lihat Detail' }) })
  await expect(rows.first()).toBeVisible({ timeout: 30_000 })
  const dialog = page.getByRole('dialog')
  for (let i = 0; i < await rows.count(); i++) {
    await rows.nth(i).getByRole('button', { name: 'Lihat Detail' }).click()
    await expect(dialog.getByRole('heading', { name: /Submission #\d+/ })).toBeVisible()
    if (await dialog.getByRole('heading', { name: `Submission #${id}` }).count()) return dialog
    await dialog.getByRole('button', { name: 'Tutup' }).click()
    await expect(dialog).toBeHidden()
  }
  throw new Error(`Submission #${id} tidak ditemukan di halaman pertama Otorisasi`)
}

async function pickFirst(page, expect, input, query) {
  await input.click()
  if (query) await input.fill(query)
  const option = page.locator('ul.fixed li.cursor-pointer').first()
  await expect(option, `tidak ada opsi untuk "${query ?? ''}"`).toBeVisible({ timeout: 15_000 })
  const label = (await option.innerText()).trim()
  await option.dispatchEvent('mousedown')
  return label
}

export async function run({ qa, expect, test }) {
  const maker = await qa.open('adm')
  const page = maker.page
  let id, employee, cashAccount

  if (process.env.CA_SUBMISSION_ID) id = Number(process.env.CA_SUBMISSION_ID) // lanjutkan submission PENDING yang sudah ada
  if (!id) await test.step('ADM: isi & simpan Penyerahan Uang Muka', async () => {
    await gotoApp(page, '/finance/transactions/cash-advance/create')
    employee = await pickFirst(page, expect, page.getByPlaceholder('Ketik nama atau nomor...'), process.env.CA_EMPLOYEE_QUERY || 'a')
    cashAccount = await pickFirst(page, expect, page.getByPlaceholder('Pilih rekening kas...'))
    await page.getByPlaceholder('Masukkan nominal...').fill(AMOUNT)
    await page.getByPlaceholder('Deskripsi singkat...').fill(NOTE)
    const posted = page.waitForResponse((r) => r.request().method() === 'POST'
      && new URL(r.url()).pathname.replace(/\/$/, '').endsWith('/api/finance/transaction/cash-advance'))
    await page.getByRole('button', { name: 'Simpan', exact: true }).click()
    const res = await posted
    const body = await res.json()
    expect(res.ok(), `POST cash-advance → ${res.status()} ${JSON.stringify(body.error ?? '')}`).toBeTruthy()
    id = Number(body.data?.submission_id ?? body.data?.id)
    expect(id, `submission id dari respons: ${JSON.stringify(body.data)}`).toBeGreaterThan(0)
    expect(body.data?.status).toBe('PENDING')
    test.info().annotations.push({ type: 'submission', description: `#${id} karyawan=${employee} kas=${cashAccount} nominal=${AMOUNT}` })
  })

  const checker = await qa.open('admall')
  await test.step('ADMALLTEST: otorisasi submission', async () => {
    const dialog = await openDrawer(checker.page, expect, id)
    await dialog.getByRole('button', { name: 'Otorisasi', exact: true }).click()
    await expect(checker.page.getByRole('dialog')).toBeHidden({ timeout: 30_000 })
  })

  await test.step('tunggu dispatcher → AUTHORIZED', async () => {
    await expect.poll(async () => {
      const r = await checker.page.request.get(`/api/finance/monitoring/authorization/submission/${id}`, { headers: XHR })
      const d = (await r.json()).data ?? {}
      if (d.dispatch_error) throw new Error(`dispatch_error: ${d.dispatch_error}`)
      return d.status
    }, { timeout: 60_000, intervals: [1000, 2000] }).toBe('AUTHORIZED')
  })
}
