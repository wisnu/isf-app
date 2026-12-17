import fs from 'node:fs'
import path from 'node:path'
import { ROOT } from '../lib/config.mjs'
import { ACCESS_DENIED, gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'upload-zis-multi-bank',
  title: 'Upload ZIS Multi Bank: baca file & preview (tanpa submit)',
  tags: ['upload', 'needs-fixture'],
  user: 'adm',
  description:
    'Pilih fixtures/zis-multi-bank.xls, klik Proses Baca File, verifikasi info batch, rekap produk, tabel; Simpan aktif hanya setelah Keterangan diisi. Tidak disubmit. Tanpa fixture → SKIP.',
}

const FIXTURE = path.join(ROOT, 'fixtures', 'zis-multi-bank.xls')

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')

  await test.step('halaman terbuka', async () => {
    await gotoApp(page, '/finance/upload/zis-multi-bank')
    await expect(page.getByRole('heading', { name: 'Upload ZIS Multi Bank' })).toBeVisible()
    await expect(page.locator('main').first()).not.toContainText(ACCESS_DENIED)
    await expect(page.getByTestId('zis-multi-bank-file')).toHaveAttribute('accept', /\.xls/)
  })

  if (!fs.existsSync(FIXTURE)) test.skip(true, 'fixture tidak ada: fixtures/zis-multi-bank.xls')

  await test.step('pilih file & baca', async () => {
    await page.getByTestId('zis-multi-bank-file').setInputFiles(FIXTURE)
    await expect(page.getByText('zis-multi-bank.xls').first()).toBeVisible()
    await page.getByRole('button', { name: /Proses Baca File/ }).click()
    await expect(page.getByText('Grand Total').first()).toBeVisible({ timeout: 30_000 })
  })

  await test.step('preview: info batch, produk, tabel', async () => {
    const main = page.locator('main').first()
    await expect(main).toContainText(/transaksi · \d+ rekening/)
    await expect(main).toContainText('Tanggal Mutasi')
    await expect(main).toContainText(/Menampilkan \d+–\d+ dari \d+ baris/)
    for (const th of ['Status', 'No. Rekening', 'Tanggal', 'Donatur', 'Nominal']) {
      await expect(main.locator('table.data-table thead')).toContainText(th)
    }
  })

  await test.step('simpan butuh keterangan batch', async () => {
    const save = page.getByRole('button', { name: /Simpan & Kirim ke Otorisasi/ })
    const invalid = await page.getByText(/baris tidak valid/).count()
    await expect(save).toBeDisabled()
    await page.locator('#zmb-description').fill('QA PREVIEW TANPA SUBMIT')
    if (invalid > 0) await expect(save).toBeDisabled()
    else await expect(save).toBeEnabled()
    // Tidak disubmit (read-only)
  })
}
