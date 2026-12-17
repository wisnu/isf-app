export const meta = {
  id: 'pagination-top',
  title: 'Daftar: paginator di ATAS tabel + "Showing X–Y of Z records"',
  tags: ['crud', 'ui-rule'],
  user: 'adm',
  description: 'Aturan CLAUDE.md #1 pada Target Penghimpunan: teks "Showing X–Y of Z records" dan kontrol halaman berada di atas tabel, bukan di bawah.',
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')
  const path = qa.data.paginationPath ?? '/fundraising/targets/collection'
  await page.goto(path)
  const table = page.locator('main table').first()
  await expect(table).toBeVisible()
  const info = page.getByText(/Showing \d+–\d+ of \d+ records/)

  await test.step('teks Showing X–Y of Z records', async () => {
    await expect(info.or(page.getByText('Tidak ada data'))).toBeVisible() // tunggu data selesai dimuat
    if (await info.count() === 0) {
      await expect(page.getByText('Tidak ada data'), 'tanpa data harus tampil "Tidak ada data"').toBeVisible()
      test.skip(true, 'daftar kosong — urutan paginator tak bisa diverifikasi')
    }
    await expect(info).toBeVisible()
  })

  await test.step('paginator berada di atas tabel', async () => {
    const [i, t] = [await info.boundingBox(), await table.boundingBox()]
    expect(i.y + i.height, 'teks Showing harus di atas tabel').toBeLessThanOrEqual(t.y + 1)
    const nav = page.getByRole('button', { name: 'Halaman berikutnya' })
    await expect(nav).toBeVisible()
    expect((await nav.boundingBox()).y, 'kontrol halaman di atas tabel').toBeLessThan(t.y)
    await expect(page.locator('main .p-paginator')).toHaveCount(0)
  })
}
