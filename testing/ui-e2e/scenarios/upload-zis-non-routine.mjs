import fs from 'node:fs'
import path from 'node:path'
import { ROOT } from '../lib/config.mjs'
import { ACCESS_DENIED, gotoApp } from '../lib/helpers.mjs'

// Fixture TIDAK di-commit (berisi nama donatur asli). Lewat env:
//   ZNR_FIXTURE=/path/mutasi.xls  ZNR_BANK_QUERY="<teks opsi rekening, mis. 'MANDIRI'>"
// Default: fixtures/zis-non-routine.xls.
const FIXTURE = process.env.ZNR_FIXTURE || path.join(ROOT, 'fixtures', 'zis-non-routine.xls')
const BANK_QUERY = process.env.ZNR_BANK_QUERY || 'MANDIRI'

export const meta = {
  id: 'upload-zis-non-routine',
  title: 'Upload ZIS Non Rutin: baca file & preview (tanpa submit)',
  tags: ['upload', 'needs-fixture'],
  user: 'adm',
  description:
    'Pilih rekening bank, pilih file mutasi (env ZNR_FIXTURE), klik Proses Baca File, verifikasi info batch, grand total, tabel; Proses Transaksi aktif hanya setelah Keterangan diisi. Tidak disubmit. Tanpa fixture → SKIP.',
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')

  await test.step('halaman terbuka', async () => {
    await gotoApp(page, '/finance/upload/zis-non-routine')
    await expect(page.getByRole('heading', { name: 'Upload ZIS Non Rutin' })).toBeVisible()
    await expect(page.locator('main').first()).not.toContainText(ACCESS_DENIED)
    await expect(page.getByRole('button', { name: /Daftar Upload/ })).toBeVisible()
    await expect(page.getByRole('button', { name: /Proses Baca File/ })).toBeDisabled()
  })

  if (!fs.existsSync(FIXTURE)) test.skip(true, `fixture tidak ada: ${FIXTURE} (set ZNR_FIXTURE)`)

  await test.step('pilih bank & file, baca', async () => {
    await page.getByPlaceholder('Pilih rekening bank...').click()
    await page.locator('li').filter({ hasText: new RegExp(BANK_QUERY, 'i') }).first().click()
    await expect(page.getByText('Nama Produk Default')).toBeVisible()
    await expect(page.getByTestId('zis-non-routine-file')).toHaveAttribute('accept', /\.xls/, { timeout: 15_000 })
    await page.getByTestId('zis-non-routine-file').setInputFiles(FIXTURE)
    await expect(page.getByText(path.basename(FIXTURE)).first()).toBeVisible()
    await page.getByRole('button', { name: /Proses Baca File/ }).click()
    await expect(page.getByText('Grand Total').first()).toBeVisible({ timeout: 30_000 })
  })

  await test.step('preview: info batch, grand total, tabel', async () => {
    const main = page.locator('main').first()
    await expect(main).toContainText(/\d+ transaksi/)
    await expect(main).toContainText('Tanggal Mutasi')
    await expect(main).toContainText(/Menampilkan \d+–\d+ dari \d+ baris/)
    for (const th of ['Status', 'Tanggal', 'Keterangan', 'Donatur', 'Nominal']) {
      await expect(main.locator('table.data-table thead')).toContainText(th)
    }
    await expect(page.getByRole('button', { name: /Baca Ulang/ })).toBeVisible()
  })

  await test.step('proses butuh keterangan', async () => {
    const save = page.getByRole('button', { name: /Proses Transaksi/ })
    const invalid = await page.getByText(/baris tidak valid/).count()
    await expect(save).toBeDisabled()
    await page.locator('#znr-description').fill('QA PREVIEW TANPA SUBMIT')
    if (invalid > 0) await expect(save).toBeDisabled()
    else await expect(save).toBeEnabled()
    // Tidak disubmit (read-only)
  })
}
