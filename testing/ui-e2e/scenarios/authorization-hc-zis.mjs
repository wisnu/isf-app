import fs from 'node:fs'
import path from 'node:path'
import { ROOT } from '../lib/config.mjs'
import { gotoApp } from '../lib/helpers.mjs'
import { openSubmissionDrawer, previewText, rejectInDrawer, submitToAuthorization } from '../lib/authorization.mjs'

export const meta = {
  id: 'authorization-hc-zis',
  title: 'Otorisasi Upload ZIS Rutin: drawer = tampilan input (submit lalu tolak)',
  tags: ['upload', 'authorization', 'write', 'needs-fixture'],
  user: 'adm',
  description:
    'Baca fixtures/zis-hc-qa.xls (periode "PERIODE QA E2E OTORISASI"), simpan & kirim ke otorisasi, buka drawer di halaman Otorisasi, ' +
    'bandingkan info batch + rekap dana + tabel dengan halaman input, lalu TOLAK submission (tidak pernah di-approve → tidak ada posting).',
}

const FIXTURE = path.join(ROOT, 'fixtures', 'zis-hc-qa.xls')
const ENTITY = 'hc_zis_upload'

export async function run({ qa, expect, test }) {
  if (!fs.existsSync(FIXTURE)) test.skip(true, 'fixture tidak ada: fixtures/zis-hc-qa.xls')
  const { page } = await qa.open('adm')
  const main = page.locator('main').first()
  let info, totals, rowCount, id

  await test.step('input: baca file', async () => {
    await gotoApp(page, '/finance/upload/zis-routine')
    await page.getByTestId('hc-zis-file').setInputFiles(FIXTURE)
    await page.getByRole('button', { name: /Proses Baca File/ }).click()
    await expect(main.getByTestId('upload-preview-totals')).toBeVisible({ timeout: 60_000 })
    if (await page.getByText(/sudah pernah diupload/).count()) {
      throw new Error('Periode QA masih tercatat (submission sebelumnya belum ditolak). Tolak submission "PERIODE QA E2E OTORISASI" di menu Otorisasi lalu ulangi.')
    }
    info = await previewText(main, 'upload-preview-info')
    totals = await previewText(main, 'upload-preview-totals')
    rowCount = (await main.getByText(/Menampilkan 1–\d+ dari [\d.]+ baris/).innerText()).trim()
    expect(info).toContain('PERIODE QA E2E OTORISASI')
  })

  await test.step('input: simpan & kirim ke otorisasi', async () => {
    id = await submitToAuthorization(page, expect)
  })

  let dialog
  try {
    await test.step('otorisasi: drawer menampilkan info yang sama', async () => {
      dialog = await openSubmissionDrawer(page, expect, ENTITY, id)
      await expect(dialog.getByTestId('upload-preview-totals')).toBeVisible()
      expect(await previewText(dialog, 'upload-preview-info')).toBe(info)
      expect(await previewText(dialog, 'upload-preview-totals')).toBe(totals)
      await expect(dialog.getByText(rowCount)).toBeVisible()
      for (const th of ['NIP', 'Nama', 'Business Area', 'Total ZIS']) {
        await expect(dialog.locator('table thead').first()).toContainText(th)
      }
      await expect(dialog.getByPlaceholder(/Cari NIP/)).toBeVisible()
      await expect(dialog.getByRole('button', { name: 'Otorisasi', exact: true })).toBeVisible()
    })
  } finally {
    await test.step('pembersihan: tolak submission (tanpa approve)', async () => {
      if (!dialog || !(await dialog.isVisible())) dialog = await openSubmissionDrawer(page, expect, ENTITY, id)
      await rejectInDrawer(page, expect, dialog)
    })
  }
}
