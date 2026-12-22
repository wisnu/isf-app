export const meta = {
  id: 'submission-history-mobile',
  title: 'Riwayat Submission di HP: kartu tanpa scroll horizontal, detail terbuka',
  tags: ['finance', 'authorization', 'mobile'],
  user: 'adm',
  description: 'Di 375px daftar Riwayat Submission tampil sebagai kartu (tanpa tabel), halaman tidak overflow, kartu membuka detail. Di 1440px tetap tabel. Read-only.',
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')
  const list = page.getByRole('list', { name: 'Daftar submission' })

  await test.step('HP 375px: kartu, tanpa tabel, tanpa overflow', async () => {
    await page.setViewportSize({ width: 375, height: 812 })
    await page.goto('/finance/monitoring/history')
    await expect(page.getByRole('heading', { name: 'Riwayat Submission', level: 1 })).toBeVisible()
    await expect(page.locator('main table')).toHaveCount(0)
    await expect(list).toBeVisible()
    await expect.poll(() => page.evaluate(() => {
      const m = document.querySelector('main')
      return Math.max(document.documentElement.scrollWidth - document.documentElement.clientWidth,
        m ? m.scrollWidth - m.clientWidth : 0)
    })).toBeLessThanOrEqual(1)
  })

  await test.step('Kartu membuka detail', async () => {
    const cards = list.getByRole('button', { name: /Lihat Detail submission #/ })
    if (!(await cards.count())) {
      test.info().annotations.push({ type: 'skip-detail', description: 'tidak ada submission pada periode default' })
      return
    }
    const label = await cards.first().getAttribute('aria-label')
    const id = label.match(/#(\d+)/)[1]
    await cards.first().click()
    await expect(page.getByText(`Submission #${id}`)).toBeVisible()
  })

  await test.step('Desktop 1440px: tetap tabel', async () => {
    await page.setViewportSize({ width: 1440, height: 900 })
    await page.goto('/finance/monitoring/history')
    await expect(page.locator('main table')).toBeVisible()
    await expect(list).toHaveCount(0)
  })
}
