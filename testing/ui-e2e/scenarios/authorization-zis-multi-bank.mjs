import fs from 'node:fs'
import path from 'node:path'
import { ROOT } from '../lib/config.mjs'
import { gotoApp } from '../lib/helpers.mjs'
import { openSubmissionDrawer, previewText, rejectInDrawer, submitToAuthorization } from '../lib/authorization.mjs'

export const meta = {
  id: 'authorization-zis-multi-bank',
  title: 'Otorisasi Upload ZIS Multi Bank: drawer = tampilan input (submit lalu tolak)',
  tags: ['upload', 'authorization', 'write', 'needs-fixture'],
  user: 'adm',
  description:
    'Baca fixtures/zis-multi-bank.xls, isi Keterangan Batch, simpan & kirim ke otorisasi, buka drawer di halaman Otorisasi, ' +
    'bandingkan info batch + rekap produk + tabel dengan halaman input, lalu TOLAK submission (tidak pernah di-approve → tidak ada posting).',
}

const FIXTURE = path.join(ROOT, 'fixtures', 'zis-multi-bank.xls')
const ENTITY = 'zis_multi_bank_upload'
const DESC = 'QA E2E OTORISASI MULTI BANK'

export async function run({ qa, expect, test }) {
  if (!fs.existsSync(FIXTURE)) test.skip(true, 'fixture tidak ada: fixtures/zis-multi-bank.xls')
  const { page } = await qa.open('adm')
  const main = page.locator('main').first()
  let info, totals, rowCount, id

  await test.step('input: baca file & isi keterangan', async () => {
    await gotoApp(page, '/finance/upload/zis-multi-bank')
    await page.getByTestId('zis-multi-bank-file').setInputFiles(FIXTURE)
    await page.getByRole('button', { name: /Proses Baca File/ }).click()
    await expect(main.getByTestId('upload-preview-totals')).toBeVisible({ timeout: 30_000 })
    await page.locator('#zmb-description').fill(DESC)
    info = await previewText(main, 'upload-preview-info')
    totals = await previewText(main, 'upload-preview-totals')
    rowCount = (await main.getByText(/Menampilkan 1–\d+ dari [\d.]+ baris/).innerText()).trim()
  })

  await test.step('input: simpan & kirim ke otorisasi', async () => {
    id = await submitToAuthorization(page, expect)
  })

  let dialog
  try {
    await test.step('otorisasi: drawer menampilkan info yang sama', async () => {
      dialog = await openSubmissionDrawer(page, expect, ENTITY, id)
      await expect(dialog.getByTestId('upload-preview-totals')).toBeVisible()
      const drawerInfo = await previewText(dialog, 'upload-preview-info')
      expect(drawerInfo).toContain(info) // drawer = info input + baris Keterangan Batch
      expect(drawerInfo.toUpperCase()).toContain(DESC)
      expect(await previewText(dialog, 'upload-preview-totals')).toBe(totals)
      await expect(dialog.getByText(rowCount)).toBeVisible()
      for (const th of ['Status', 'No. Rekening', 'Tanggal', 'Donatur', 'Nominal']) {
        await expect(dialog.locator('table thead').first()).toContainText(th)
      }
      await expect(dialog.getByRole('button', { name: 'Otorisasi', exact: true })).toBeVisible()
    })
  } finally {
    await test.step('pembersihan: tolak submission (tanpa approve)', async () => {
      if (!dialog || !(await dialog.isVisible())) dialog = await openSubmissionDrawer(page, expect, ENTITY, id)
      await rejectInDrawer(page, expect, dialog)
    })
  }
}
