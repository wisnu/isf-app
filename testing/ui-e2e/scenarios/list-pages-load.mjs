export const meta = {
  id: 'list-pages-load',
  title: 'Daftar Proposal, Uang Muka dan LPJ Uang Muka memuat tanpa error API (#45, #46)',
  tags: ['smoke', 'distribution', 'finance'],
  user: 'adm',
  description: 'Buka tiga halaman daftar dengan filter tanggal default; semua panggilan /api/ harus < 400 dan tidak ada alert error. Read-only.',
}

const PAGES = ['/distribution/proposal', '/finance/transactions/cash-advance', '/finance/transactions/cash-advance-lpj']

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')
  for (const path of PAGES) {
    await test.step(path, async () => {
      const failed = []
      const onResponse = (res) => {
        const url = new URL(res.url())
        if (url.pathname.startsWith('/api/') && res.status() >= 400) failed.push(`${res.status()} ${url.pathname}`)
      }
      page.on('response', onResponse)
      await page.goto(path)
      await page.waitForLoadState('networkidle')
      page.off('response', onResponse)
      expect(failed, `API gagal di ${path}`).toEqual([])
      await expect(page.locator('main').getByText(/Terjadi kesalahan pada server|Not Found/)).toHaveCount(0)
    })
  }
}
