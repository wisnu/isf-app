// Helper skenario upload → otorisasi (submit, buka drawer, tolak sebagai pembersihan).
// `expect` diteruskan dari skenario (impor lib/fixtures.mjs di sini membuat impor melingkar).
import { gotoApp } from './helpers.mjs'

export const REJECT_NOTE = 'QA E2E: dibatalkan otomatis setelah cek tampilan drawer'

/** Teks section preview (info / totals) tanpa spasi berlebih, untuk dibandingkan input vs drawer. */
export async function previewText(scope, testId) {
  const text = await scope.getByTestId(testId).innerText()
  return text.replace(/\s+/g, ' ').trim()
}

/** Klik "Simpan & Kirim ke Otorisasi" → "Ya, Kirim"; kembalikan nomor submission. */
export async function submitToAuthorization(page, expect) {
  await page.getByRole('button', { name: /Simpan & Kirim ke Otorisasi/ }).click()
  await page.getByRole('button', { name: 'Ya, Kirim' }).click()
  const msg = page.getByText(/Submission #\d+/).first()
  await expect(msg).toBeVisible({ timeout: 60_000 })
  const id = Number((await msg.innerText()).match(/Submission #(\d+)/)[1])
  expect(id).toBeGreaterThan(0)
  return id
}

/** Buka halaman Otorisasi, filter jenis, lalu buka drawer submission `id`. */
export async function openSubmissionDrawer(page, expect, entityType, id) {
  await gotoApp(page, '/finance/monitoring/authorization')
  const filter = page.locator('select', { has: page.locator(`option[value="${entityType}"]`) })
  await filter.selectOption(entityType)
  const rows = page.locator('table.data-table tbody tr', { has: page.getByRole('button', { name: 'Lihat Detail' }) })
  await expect(rows.first()).toBeVisible({ timeout: 30_000 })
  const dialog = page.getByRole('dialog')
  const n = await rows.count()
  for (let i = 0; i < n; i++) {
    await rows.nth(i).getByRole('button', { name: 'Lihat Detail' }).click()
    await expect(dialog.getByRole('heading', { name: /Submission #\d+/ })).toBeVisible()
    if (await dialog.getByRole('heading', { name: `Submission #${id}` }).count()) return dialog
    await dialog.getByRole('button', { name: 'Tutup' }).click()
    await expect(dialog).toBeHidden()
  }
  throw new Error(`Submission #${id} tidak ditemukan di daftar Otorisasi (${entityType})`)
}

/** Tolak submission dari drawer (pembersihan agar DB dev tidak menyisakan PENDING). */
export async function rejectInDrawer(page, expect, dialog) {
  await dialog.getByRole('button', { name: 'Tolak', exact: true }).click()
  await dialog.getByPlaceholder('Alasan penolakan (wajib)').fill(REJECT_NOTE)
  await dialog.getByRole('button', { name: 'Konfirmasi Tolak' }).click()
  await expect(page.getByRole('dialog')).toBeHidden({ timeout: 30_000 })
}
