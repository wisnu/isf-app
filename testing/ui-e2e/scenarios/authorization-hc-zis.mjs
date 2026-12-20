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
  let info, totals, rowCount, id, summary, fullPayload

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
      const listResponse = page.waitForResponse(response => {
        const url = new URL(response.url())
        return response.request().method() === 'GET'
          && url.pathname.endsWith('/authorization/pending/')
          && url.searchParams.get('entity_type') === ENTITY
      })
      const detailResponse = page.waitForResponse(response =>
        response.request().method() === 'GET'
        && new URL(response.url()).pathname.endsWith(`/authorization/submission/${id}`))
      const [list, detail, openedDrawer] = await Promise.all([
        listResponse, detailResponse, openSubmissionDrawer(page, expect, ENTITY, id),
      ])
      dialog = openedDrawer
      expect(list.ok()).toBeTruthy()
      expect(detail.ok()).toBeTruthy()
      const listRow = (await list.json()).data.rows.find(row => row.id === id)
      expect(listRow).toBeDefined()
      const listPayload = listRow.payload
      fullPayload = (await detail.json()).data.payload
      summary = listPayload._list_summary
      expect(listPayload).not.toHaveProperty('items')
      expect(listPayload).not.toHaveProperty('rows')
      expect(summary.total_rows).toBe(fullPayload.items.length)
      expect(summary.total_amount).toBe(fullPayload.totals.grand_total)
      expect(JSON.stringify(listPayload).length).toBeLessThan(JSON.stringify(fullPayload).length)
      const pendingRow = page.getByRole('row').filter({ hasText: fullPayload.batch_period_desc })
      const format = new Intl.NumberFormat('id-ID')
      await expect(pendingRow).toContainText(`${format.format(summary.total_rows)} (${format.format(summary.posted_rows)} diposting)`)
      await expect(pendingRow.getByRole('cell', { name: format.format(summary.total_amount), exact: true })).toBeVisible()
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

  await test.step('riwayat: list ringkas dan detail dimuat ketika diklik', async () => {
    const listResponse = page.waitForResponse(response =>
      response.request().method() === 'GET'
      && new URL(response.url()).pathname.endsWith('/authorization/my-submissions/'))
    const [list] = await Promise.all([
      listResponse, gotoApp(page, '/finance/monitoring/history'),
    ])
    expect(list.ok()).toBeTruthy()
    const row = (await list.json()).data.rows.find(row => row.id === id)
    expect(row).toBeDefined()
    expect(row.status).toBe('REJECTED')
    expect(row.payload).not.toHaveProperty('items')
    expect(row.payload._list_summary).toEqual(summary)
    const historyRow = page.getByRole('row').filter({ has: page.getByRole('cell', { name: `#${id}`, exact: true }) })
    await expect(historyRow).toBeVisible()
    const detailResponse = page.waitForResponse(response =>
      response.request().method() === 'GET'
      && new URL(response.url()).pathname.endsWith(`/authorization/my-submissions/${id}`))
    const [detail] = await Promise.all([
      detailResponse, historyRow.getByRole('button', { name: 'Lihat Detail' }).click(),
    ])
    expect(detail.ok()).toBeTruthy()
    expect((await detail.json()).data.payload.items).toEqual(fullPayload.items)
    const drawer = page.getByRole('dialog')
    await expect(drawer.getByRole('heading', { name: `Submission #${id}` })).toBeVisible()
    expect(await previewText(drawer, 'upload-preview-totals')).toBe(totals)
    await drawer.getByRole('button', { name: 'Tutup' }).click()
  })
}
