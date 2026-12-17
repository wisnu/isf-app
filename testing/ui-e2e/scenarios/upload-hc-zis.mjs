import fs from 'node:fs'
import path from 'node:path'
import { ROOT } from '../lib/config.mjs'
import { ACCESS_DENIED } from '../lib/helpers.mjs'

export const meta = {
  id: 'upload-hc-zis',
  title: 'Upload ZIS Multi Bank / HC-ZIS: halaman & pemilihan file',
  tags: ['upload', 'needs-fixture'],
  user: 'adm',
  description: 'Buka form Upload ZIS Multi Bank, pastikan input file (.xls/.xlsx) ada; bila fixtures/zis-multi-bank.xlsx tersedia, file dipilih (TIDAK disubmit — read-only). Tanpa fixture → SKIP.',
}

const FIXTURE = path.join(ROOT, 'fixtures', 'zis-multi-bank.xlsx')

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')

  await test.step('halaman upload terbuka', async () => {
    await page.goto('/finance/upload/zis-multi-bank')
    await expect(page.getByRole('heading', { name: 'Upload ZIS Multi Bank' })).toBeVisible()
    await expect(page.locator('main').first()).not.toContainText(ACCESS_DENIED)
    await expect(page.locator('input[type="file"]')).toHaveAttribute('accept', /xlsx/)
  })

  if (!fs.existsSync(FIXTURE)) test.skip(true, `fixture tidak ada: fixtures/${path.basename(FIXTURE)} — halaman terverifikasi, pemilihan file dilewati`)

  await test.step('pilih file fixture (tanpa submit)', async () => {
    await page.locator('input[type="file"]').setInputFiles(FIXTURE)
    await expect(page.getByText(path.basename(FIXTURE))).toBeVisible()
  })
}
