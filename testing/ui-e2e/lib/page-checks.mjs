import { ACCESS_DENIED, gotoApp } from './helpers.mjs'

// Lookup filter dibutuhkan saat mount, berbeda dengan request data laporan.
const isReportData = (url) => {
  const path = new URL(url).pathname
  return /^\/api\/.*\/reports?\//i.test(path) && !/\/(branches|accounts|cash-accounts)$/.test(path)
}

async function dashboard(page, { expect, test }) {
  await test.step('Kartu KPI atau grafik tampil', async () => {
    await expect(page.locator('main :is(.rounded-2xl.border, .rounded-xl.border, canvas):visible').first()).toBeVisible()
    await expect(page.locator('main')).not.toContainText(/Gagal memuat|tidak dapat dimuat/i)
  })
}

async function list(page, { expect, test }) {
  await test.step('Daftar atau prompt kosong tampil', async () => {
    const tables = page.locator('main table:visible')
    const empty = page.locator('main').getByText(/Tidak ada|Belum ada|Klik "Tampilkan"|Atur filter|Pilih.*tahun/i)
    await expect(tables.or(empty).first()).toBeVisible()
    await expect(page.locator('main table tbody').getByText(/^Memuat[.…]*$/i)).toHaveCount(0)
  })
  await test.step('Jumlah dan paginator di atas tabel berisi data', async () => {
    const tables = page.locator('main table:visible').filter({ has: page.locator('tbody tr td:nth-child(2)') })
    for (const table of await tables.all()) {
      const main = page.locator('main')
      const info = main.getByText(/Showing\s+[\d.,]+\s*[–-]\s*[\d.,]+\s+of\s+[\d.,]+/)
      const next = main.getByRole('button', { name: 'Halaman berikutnya' })
      await expect(info.first()).toBeVisible()
      await expect(next.first()).toBeVisible()
      const box = await table.boundingBox()
      const countBox = await info.first().boundingBox()
      const navBox = await next.first().boundingBox()
      expect(countBox.y + countBox.height, 'Showing berada di atas tabel').toBeLessThanOrEqual(box.y + 1)
      expect(navBox.y + navBox.height, 'paginator berada di atas tabel').toBeLessThanOrEqual(box.y + 1)
      await expect(main.locator('.p-paginator')).toHaveCount(0)
    }
  })
}

async function report(page, { expect, test }, dataCalls, extra) {
  const main = page.locator('main')
  const prompt = main.getByText('Atur filter lalu klik "Tampilkan"', { exact: true })
  await test.step('Mount tanpa request data, prompt tampil, Export nonaktif', async () => {
    await expect(prompt).toBeVisible()
    await expect(main.getByRole('button', { name: /Export Excel/i })).toBeDisabled()
    expect(dataCalls, 'request data laporan saat mount').toEqual([])
  })
  if (extra) await test.step('Isi filter laporan', () => extra(page, { expect, test }))
  await test.step('Tampilkan memuat data laporan', async () => {
    const show = main.getByRole('button', { name: 'Tampilkan', exact: true })
    await expect(show).toBeEnabled()
    expect(dataCalls, 'request data sebelum klik Tampilkan').toEqual([])
    const response = page.waitForResponse((r) => isReportData(r.url()))
    await show.click()
    expect((await response).status()).toBeLessThan(400)
    await expect(prompt).toBeHidden()
    await expect(show).toBeEnabled()
  })
}

async function form(page, { expect, test }) {
  await test.step('Field formulir tampil', async () => {
    const fields = page.locator('main :is(input:not([type=hidden]), textarea, select, [role=combobox]):visible')
    await expect(fields.first()).toBeVisible()
  })
}

async function upload(page, { expect, test }) {
  await test.step('Input file dan kontrol upload tampil', async () => {
    const file = page.locator('main input[type=file]')
    await expect(file).toBeAttached()
    // Upload ZIS memakai input tersembunyi di belakang drop zone.
    const picker = page.locator('main input[type=file]:visible').or(page.getByText(/Pilih atau seret file/i))
    await expect(picker.first()).toBeVisible()
    const process = page.locator('main').getByRole('button', { name: /Proses Baca File|Parse File|Baca & Validasi File/i })
    await expect(process).toBeVisible()
    await expect(process).toBeDisabled()
    const save = page.locator('main').getByRole('button', { name: /Simpan|Proses Transaksi/i })
    // Tombol simpan pada beberapa halaman baru dirender setelah preview.
    for (const button of await save.all()) await expect(button).toBeDisabled()
  })
}

const checks = { dashboard, list, report, form, upload }

export function menuScenarios(module, groups, menus) {
  return menus.map((entry) => {
    const { group, menu, path, key, type, user = 'adm', heading = menu, skip, allow, extra } = entry
    const slug = path.replace(new RegExp(`^/${module}(?=/|$)`), '').replace(/^\//, '').replace(/^reports\//, 'report/').replaceAll('/', '-') || 'dashboard-overview'
    return {
      meta: {
        id: `${module}-${slug}`, title: `${group}: ${menu}`, tags: [...new Set([module, `${module}-${groups[group]}`, type])],
        user, description: `${path} — cek halaman ${type} (read-only)`,
      },
      async run({ qa, expect, test }) {
        for (const [name, description] of Object.entries({ module, group, menu, path, menu_key: key })) {
          test.info().annotations.push({ type: name, description })
        }
        if (skip) test.skip(true, skip)
        const { page, guard } = await qa.open(user)
        if (allow) guard.allow(allow)
        const failures = []
        const dataCalls = []
        page.on('response', (r) => {
          const url = new URL(r.url())
          const message = `${r.status()} ${r.request().method()} ${url.pathname}`
          if (url.pathname.startsWith('/api/') && r.status() >= 400 && !allow?.test(message)) failures.push(message)
        })
        page.on('request', (r) => {
          if (type === 'report' && isReportData(r.url())) dataCalls.push(`${r.method()} ${new URL(r.url()).pathname}`)
        })
        try {
          await test.step('Buka halaman dan cek heading', async () => {
            await gotoApp(page, new URL(path, qa.cfg.baseUrl).href)
            await expect(page).not.toHaveURL(/\/login(?:[/?#]|$)/)
            await expect(page.locator('main').getByRole('heading', { name: heading }).first()).toBeVisible()
            await expect(page.locator('main')).not.toContainText(ACCESS_DENIED)
          })
          if (extra && type !== 'report') await test.step('Cek khusus menu', () => extra(page, { expect, test }))
          await checks[type](page, { expect, test }, dataCalls, extra)
          await test.step('Tidak ada error API atau server', async () => {
            await page.waitForLoadState('networkidle', { timeout: 10000 }).catch(() => {})
            await expect(page).not.toHaveURL(/\/login(?:[/?#]|$)/)
            await expect(page.locator('main')).not.toContainText(ACCESS_DENIED)
            await expect(page.getByRole('alert').filter({ hasText: /server error|internal server|request failed|failed to fetch|kesalahan server|gagal|tidak dapat dimuat|terjadi kesalahan/i })).toHaveCount(0)
            expect(failures, 'response API >= 400').toEqual([])
            guard.assertClean()
          })
          if (qa.cfg.screenshot === 'always') {
            await test.info().attach('screenshot', { body: await page.screenshot(), contentType: 'image/png' })
          }
        } catch (error) {
          // qa.open memakai konteks manual; simpan screenshot sebelum konteks ditutup.
          if (qa.cfg.screenshot !== 'off') {
            const body = await page.screenshot().catch(() => undefined)
            if (body) await test.info().attach('screenshot', { body, contentType: 'image/png' }).catch(() => {})
          }
          throw error
        }
      },
    }
  })
}
