import fs from 'node:fs'
import path from 'node:path'
import { ROOT } from '../lib/config.mjs'
import { ACCESS_DENIED, gotoApp } from '../lib/helpers.mjs'

export const meta = {
  id: 'upload-hc-zis',
  title: 'Upload ZIS Rutin (HC): baca file & preview (tanpa submit)',
  tags: ['upload', 'needs-fixture'],
  user: 'adm',
  description:
    'Pilih fixtures/zis-hc.xls, klik Proses Baca File, verifikasi info batch, rekap per dana, tabel + pagination atas. Tidak disubmit (read-only). Tanpa fixture → SKIP.',
}

const FIXTURE = path.join(ROOT, 'fixtures', 'zis-hc.xls')

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')

  await test.step('halaman terbuka', async () => {
    await gotoApp(page, '/finance/upload/zis-routine')
    await expect(page.getByRole('heading', { name: 'Upload ZIS Rutin' })).toBeVisible()
    await expect(page.locator('main').first()).not.toContainText(ACCESS_DENIED)
    await expect(page.getByTestId('hc-zis-file')).toHaveAttribute('accept', /\.xls/)
    await expect(page.getByRole('button', { name: /Proses Baca File/ })).toBeDisabled()
  })

  if (!fs.existsSync(FIXTURE)) test.skip(true, 'fixture tidak ada: fixtures/zis-hc.xls')

  await test.step('pilih file & baca', async () => {
    await page.getByTestId('hc-zis-file').setInputFiles(FIXTURE)
    await expect(page.getByText('zis-hc.xls').first()).toBeVisible()
    await page.getByRole('button', { name: /Proses Baca File/ }).click()
    await expect(page.getByText('Grand Total').first()).toBeVisible({ timeout: 60_000 })
  })

  await test.step('preview: info batch, rekap dana, tabel', async () => {
    const main = page.locator('main').first()
    await expect(main).toContainText(/PERIODE \w+ \d{4}/)
    for (const label of ['Zakat', 'Infaq / Shodaqoh', 'Anak Asuh', 'Anak Yatim', 'Wakaf', 'Taqurma']) {
      await expect(main.getByText(label, { exact: true }).first()).toBeVisible()
    }
    await expect(main).toContainText(/Menampilkan 1–25 dari [\d.]+ baris/)
    await expect(main.locator('table.data-table tbody tr')).toHaveCount(25)
    for (const th of ['NIP', 'Nama', 'Business Area', 'Total ZIS']) {
      await expect(main.locator('table.data-table thead')).toContainText(th)
    }
  })

  await test.step('filter & cari', async () => {
    const main = page.locator('main').first()
    await main.getByRole('button', { name: 'Bernominal' }).click()
    await expect(main).toContainText(/dari [\d.]+ baris/)
    await main.getByPlaceholder(/Cari NIP/).fill('zzzz-tidak-ada')
    await expect(main).toContainText('Tidak ada baris yang cocok')
    await main.getByPlaceholder(/Cari NIP/).fill('')
  })

  await test.step('tombol simpan konsisten dengan status duplikat', async () => {
    const dup = await page.getByText(/sudah pernah diupload/).count()
    const save = page.getByRole('button', { name: /Simpan & Kirim ke Otorisasi/ })
    if (dup > 0) await expect(save).toBeDisabled()
    else await expect(save).toBeEnabled()
    // Tidak disubmit (read-only)
  })
}
