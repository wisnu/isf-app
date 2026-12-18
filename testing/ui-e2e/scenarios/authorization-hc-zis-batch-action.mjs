import { gotoApp } from '../lib/helpers.mjs'
import { openSubmissionDrawer, rejectInDrawer } from '../lib/authorization.mjs'

export const meta = {
  id: 'authorization-hc-zis-batch-action',
  title: 'Daftar ZIS Rutin → Update Tanggal & Hapus batch → drawer Otorisasi (submit lalu tolak)',
  tags: ['upload', 'authorization', 'write'],
  user: ['rais', 'adm'],
  description:
    'RAIS (cabang 001) membuka Daftar Upload ZIS Rutin, mengajukan "Update Tanggal" lalu "Hapus" untuk batch teratas yang ' +
    'sudah terotorisasi. Tiap pengajuan: toast menyebut Submission #N; ADM membuka drawer di Otorisasi (periode, jumlah baris, ' +
    'tanggal lama → baru / "akan dihapus") lalu MENOLAK submission (tidak pernah di-approve → batch tidak berubah). ' +
    'Butuh minimal satu batch ZIS Rutin cabang 001 berstatus Terotorisasi.',
}

const NEW_DATE = '31-12-2026'

/** Ajukan aksi dari daftar batch (sebagai maker); kembalikan { id, period }. */
async function submitAction(page, expect, kind) {
  await gotoApp(page, '/finance/upload/zis-routine/list')
  const row = page.locator('table.data-table tbody tr', { hasText: 'Terotorisasi' }).first()
  await expect(row).toBeVisible({ timeout: 30_000 })
  const period = (await row.locator('td').first().innerText()).trim()
  const dialog = page.getByRole('dialog')
  if (kind === 'update') {
    await row.getByRole('button', { name: 'Update Tanggal' }).click()
    const input = dialog.locator('input').first()
    await input.fill(NEW_DATE)
    await input.press('Enter')
    await dialog.getByRole('button', { name: 'Simpan' }).click()
  } else {
    await row.getByRole('button', { name: 'Hapus' }).click()
    await dialog.getByRole('button', { name: 'Hapus', exact: true }).click()
  }
  const msg = page.getByText(/dikirim ke otorisasi \(Submission #\d+\)/).first()
  await expect(msg).toBeVisible({ timeout: 30_000 })
  const id = Number((await msg.innerText()).match(/Submission #(\d+)/)[1])
  return { id, period }
}

export async function run({ qa, expect, test }) {
  const { page: maker } = await qa.open('rais')
  const { page: checker } = await qa.open('adm')

  for (const [kind, entity] of [['update', 'hc_zis_update_date'], ['delete', 'hc_zis_delete']]) {
    let sub, dialog
    await test.step(`${entity}: ajukan dari Daftar Upload ZIS Rutin`, async () => {
      sub = await submitAction(maker, expect, kind)
      expect(sub.id).toBeGreaterThan(0)
    })
    try {
      await test.step(`${entity}: drawer + ringkasan di Otorisasi`, async () => {
        dialog = await openSubmissionDrawer(checker, expect, entity, sub.id)
        await expect(dialog).toContainText(sub.period)
        await expect(dialog).toContainText('Jumlah baris')
        if (kind === 'update') await expect(dialog).toContainText(NEW_DATE)
        else await expect(dialog).toContainText('akan dihapus')
        await dialog.getByRole('button', { name: 'Tutup' }).click()
        await expect(dialog).toBeHidden()
        const row = checker.locator('table.data-table tbody tr', { hasText: `#${sub.id}` }).or(
          checker.locator('table.data-table tbody tr', { hasText: sub.period })).first()
        await expect(row).toContainText(sub.period)
      })
    } finally {
      await test.step(`${entity}: pembersihan — tolak submission`, async () => {
        if (!dialog || !(await dialog.isVisible())) dialog = await openSubmissionDrawer(checker, expect, entity, sub.id)
        await rejectInDrawer(checker, expect, dialog)
      })
    }
  }
}
