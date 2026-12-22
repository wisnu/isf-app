export const meta = {
  id: 'table-stack-mobile',
  title: 'Tabel daftar (v-stack-mobile) jadi kartu berlabel di HP, tetap tabel di desktop',
  tags: ['mobile', 'smoke'],
  user: 'adm',
  description: 'Rekening Bank di 375px: header tabel tersembunyi, tiap sel punya label kolom, halaman tidak overflow. Di 1440px header tampil. Read-only.',
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')
  const table = page.locator('main table[data-stack]').first()

  await test.step('HP 375px: kartu berlabel', async () => {
    await page.setViewportSize({ width: 375, height: 812 })
    await page.goto('/finance/bank')
    await expect(table).toBeAttached()
    await expect(table.locator('thead')).toBeHidden()
    const cell = table.locator('tbody td[data-label="Nama Rekening"]').first()
    await expect(cell).toBeVisible()
    await expect.poll(() => page.evaluate(() => {
      const m = document.querySelector('main')
      return Math.max(document.documentElement.scrollWidth - innerWidth, m ? m.scrollWidth - m.clientWidth : 0)
    })).toBeLessThanOrEqual(1)
  })

  await test.step('Desktop 1440px: tetap tabel dengan header', async () => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await expect(table.locator('thead')).toBeVisible()
    await expect(table.locator('thead th', { hasText: 'Nama Rekening' })).toBeVisible()
  })
}
