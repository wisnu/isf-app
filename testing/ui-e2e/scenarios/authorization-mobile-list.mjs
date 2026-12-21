export const meta = {
  id: 'authorization-mobile-list',
  title: 'Otorisasi mobile: kartu, aksi massal, dan deep link',
  tags: ['authorization', 'mobile', 'pwa'],
  user: 'adm',
  endsSession: true,
  description: '375×812: kartu, pilihan PENDING, bulk approve/reject mock, deep link dan redirect login. 1280×800: tabel desktop. Data sintetis, tanpa penulisan DB.',
}

const path = '/finance/monitoring/authorization'
const fixtures = [
  { entity_type: 'penghimpunan', entity_label: 'Penghimpunan', payload: { donor_name: 'Donatur QA', payment_type: 'C', items: [{ amount: 150000 }] } },
  { entity_type: 'coa', entity_label: 'COA', payload: { action: 'create', account_code: 'QA001', account_name: 'Akun QA' } },
  { entity_type: 'bank', entity_label: 'Bank', payload: { action: 'edit', account_name: 'Bank QA', bank_account_no: 'QA123' } },
  { entity_type: 'coa', entity_label: 'COA diproses', payload: { action: 'delete', account_code: 'QA002', account_name: 'Akun proses QA' } },
].map((row, i) => ({
  ...row,
  id: 990101 + i,
  status: i === 3 ? 'PROCESSING' : 'PENDING',
  branch_code: '001',
  submitted_by: 'QAMOCK',
  submitted_at: '2026-12-18T09:00:00+07:00',
  level_current: 0,
  level_required: 1,
  approval_log: [],
  dispatch_error: null,
}))

const ok = (data) => ({
  status: 200,
  contentType: 'application/json',
  body: JSON.stringify({ data, meta: { request_id: 'qa-mock' } }),
})

async function mockAuthorization(page) {
  let rows = [...fixtures]
  const decisions = []
  await page.route('**/api/finance/monitoring/authorization/pending/**', (route) =>
    route.fulfill(ok({ rows, pagination: { page: 1, limit: 25, total: rows.length, total_pages: 1 } })))
  await page.route(/\/api\/finance\/monitoring\/authorization\/submission\/\d+(\?.*)?$/, (route) => {
    const id = Number(new URL(route.request().url()).pathname.split('/').pop())
    return route.fulfill(ok(fixtures.find((row) => row.id === id)))
  })
  // Seluruh aksi keputusan dijawab mock, termasuk aksi satuan dari drawer.
  await page.route(/\/api\/finance\/monitoring\/authorization\/(bulk\/(approve|reject)|submission\/\d+\/(approve|reject))(\?.*)?$/, (route) => {
    const request = route.request()
    const endpoint = new URL(request.url()).pathname
    const body = request.postDataJSON()
    const ids = body.ids ?? [Number(endpoint.split('/').at(-2))]
    decisions.push({ endpoint, method: request.method(), body })
    rows = rows.filter((row) => !ids.includes(row.id))
    return route.fulfill(ok(endpoint.includes('/bulk/') ? ids.map((id) => ({ id })) : { id: ids[0] }))
  })
  return decisions
}

export async function run({ qa, expect, test }) {
  const { page } = await qa.open('adm')
  const decisions = await mockAuthorization(page)
  const cards = page.getByRole('list', { name: 'Daftar submission' })
  const checkbox = (id) => cards.getByRole('checkbox', { name: `Pilih submission #${id}` })
  const dialog = page.getByRole('dialog')
  const detail = (id) => cards.getByRole('button', { name: `Lihat Detail submission #${id}` })

  await test.step('HP: kartu dan seleksi tanpa scroll horizontal', async () => {
    await page.setViewportSize({ width: 375, height: 812 })
    await page.goto(path)
    await expect(cards.getByRole('listitem')).toHaveCount(4)
    await expect(page.locator('table.data-table')).toHaveCount(0)
    await expect(checkbox(990104)).toBeDisabled()
    await expect(page.getByText('Showing 1–4 of 4 submission')).toBeVisible()
    const overflow = await page.evaluate(() => Math.max(
      document.documentElement.scrollWidth - document.documentElement.clientWidth,
      document.querySelector('main').scrollWidth - document.querySelector('main').clientWidth,
    ))
    expect(overflow).toBeLessThanOrEqual(0)
    await page.getByRole('checkbox', { name: 'Pilih semua' }).check()
    await expect(page.getByText('3 dipilih')).toBeVisible()
    await page.getByRole('checkbox', { name: 'Pilih semua' }).uncheck()
    await checkbox(990101).check()
    await checkbox(990102).check()
    await expect(page.getByText('2 dipilih')).toBeVisible()
    const approve = page.getByRole('button', { name: 'Otorisasi (2)', exact: true })
    const reject = page.getByRole('button', { name: 'Tolak (2)', exact: true })
    await expect(approve).toBeVisible()
    await expect(reject).toBeVisible()
    const nav = await page.getByRole('navigation', { name: 'Navigasi bawah' }).boundingBox()
    for (const action of [approve, reject]) {
      const box = await action.boundingBox()
      expect(box.height).toBeGreaterThanOrEqual(44)
      expect(box.y + box.height).toBeLessThanOrEqual(nav.y)
    }
    await reject.click()
    await expect(page.getByRole('button', { name: 'Konfirmasi', exact: true })).toBeDisabled()
    await reject.click()
    await approve.click()
    await expect.poll(() => decisions.length).toBe(1)
    expect(decisions[0]).toEqual({
      endpoint: '/api/finance/monitoring/authorization/bulk/approve',
      method: 'POST',
      body: { ids: [990101, 990102] },
    })
    await expect(cards.getByRole('listitem')).toHaveCount(2)
  })

  await test.step('HP: buka kartu, deep link di luar daftar, dan tutup drawer', async () => {
    await detail(990103).click()
    await expect(page).toHaveURL(/\?id=990103$/)
    await expect(dialog.getByRole('heading', { name: 'Submission #990103' })).toBeVisible()
    await dialog.getByRole('button', { name: 'Tutup' }).click()
    await expect(dialog).toBeHidden()
    await expect(page).toHaveURL(new RegExp(path + '$'))
    await page.goto(path + '?id=990101')
    await expect(dialog.getByRole('heading', { name: 'Submission #990101' })).toBeVisible()
    await dialog.getByRole('button', { name: 'Tutup' }).click()
    await expect(page).toHaveURL(new RegExp(path + '$'))
    await expect(dialog).toBeHidden()
  })

  await test.step('HP: bulk reject dengan alasan', async () => {
    await checkbox(990103).check()
    await page.getByRole('button', { name: 'Tolak (1)', exact: true }).click()
    const confirm = page.getByRole('button', { name: 'Konfirmasi', exact: true })
    await expect(confirm).toBeDisabled()
    await page.getByPlaceholder('Alasan penolakan').fill('Alasan QA sintetis')
    await expect(confirm).toBeEnabled()
    await confirm.click()
    await expect.poll(() => decisions.length).toBe(2)
    expect(decisions[1]).toEqual({
      endpoint: '/api/finance/monitoring/authorization/bulk/reject',
      method: 'POST',
      body: { ids: [990103], notes: 'Alasan QA sintetis' },
    })
    await expect(cards.getByRole('listitem')).toHaveCount(1)
  })

  await test.step('Desktop: tabel lama, tanpa kartu', async () => {
    await page.setViewportSize({ width: 1280, height: 800 })
    await expect(page.getByRole('columnheader', { name: 'Jenis', exact: true })).toBeVisible()
    await expect(cards).toHaveCount(0)
  })

  await test.step('Deep link setelah login dari sesi anonim', async () => {
    const { page: loginPage, guard } = await qa.anonymous()
    guard.allow(/status of 401.*\/api\/auth\/me/)
    await mockAuthorization(loginPage)
    await loginPage.setViewportSize({ width: 375, height: 812 })
    await loginPage.goto(path + '?id=990103')
    await expect(loginPage).toHaveURL(/\/login\?/)
    const credentials = qa.creds('adm')
    await loginPage.getByLabel('Username').fill(credentials.username)
    await loginPage.getByLabel('Password', { exact: true }).fill(credentials.password)
    await loginPage.getByRole('button', { name: 'Masuk', exact: true }).click()
    await expect(loginPage).toHaveURL(/\?id=990103$/)
    await expect(loginPage.getByRole('dialog').getByRole('heading', { name: 'Submission #990103' })).toBeVisible()
  })
}
