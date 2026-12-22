export const meta = {
  id: 'transaction-form-mobile',
  title: 'Form transaksi di HP: rincian bertumpuk, Simpan di bawah rincian, input ramah sentuh (#44)',
  tags: ['mobile', 'finance'],
  user: 'adm',
  description: 'Pengeluaran Amil & Penyaluran Dana di 375px (touch): tabel rincian jadi kartu berlabel, Ringkasan/Simpan setelah rincian, input ≥ 44px, tanpa overflow. Tidak menyimpan.',
}

async function touch(page) {
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 })
  await page.setViewportSize({ width: 375, height: 812 })
}

async function noOverflow(page, expect) {
  await expect.poll(() => page.evaluate(() => {
    const m = document.querySelector('main')
    return Math.max(document.documentElement.scrollWidth - innerWidth, m ? m.scrollWidth - m.clientWidth : 0)
  })).toBeLessThanOrEqual(1)
}

async function inputsTouchSized(page, expect) {
  const coarse = await page.evaluate(() => matchMedia('(pointer: coarse)').matches)
  if (!coarse) return
  const heights = await page.locator('main input:visible:not([type=checkbox]):not([type=radio]):not([type=date])').evaluateAll(
    (els) => els.map((e) => Math.round(e.getBoundingClientRect().height)))
  expect(heights.length).toBeGreaterThan(0)
  for (const h of heights) expect(h).toBeGreaterThanOrEqual(44)
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')
  await touch(page)

  await test.step('Pengeluaran Amil: rincian kartu, Ringkasan setelah rincian', async () => {
    await page.goto('/finance/transactions/amil-expense/create')
    const table = page.locator('main table[data-stack]').first()
    await expect(table).toBeAttached()
    await expect(table.locator('thead')).toBeHidden()
    await expect(table.locator('td[data-label="Deskripsi"] input')).toBeVisible()
    const order = await page.evaluate(() => {
      const heads = [...document.querySelectorAll('main h2')]
      const y = (t) => heads.find((h) => h.textContent.trim().toUpperCase() === t)?.getBoundingClientRect().top ?? -1
      return { detail: y('DETAIL PENGELUARAN'), summary: y('RINGKASAN') }
    })
    expect(order.detail).toBeGreaterThan(0)
    expect(order.summary).toBeGreaterThan(order.detail)
    await inputsTouchSized(page, expect)
    await noOverflow(page, expect)
  })

  await test.step('Penyaluran Dana: baris item bertumpuk + tombol Simpan menempel di bawah', async () => {
    await page.goto('/finance/transactions/fund-distribution/create')
    await page.getByRole('button', { name: /Tambah Item/ }).first().click()
    await expect(page.locator('main').getByText('Jumlah (Rp) *', { exact: true }).filter({ visible: true }).first()).toBeVisible()
    const save = page.getByRole('button', { name: 'Simpan & Submit' })
    await expect(save).toBeVisible()
    const box = await save.boundingBox()
    expect(box.y + box.height).toBeLessThanOrEqual(812)
    await inputsTouchSized(page, expect)
    await noOverflow(page, expect)
  })
}
