#!/usr/bin/env node
// Audit responsif semua route (#42): buka tiap route statis di HP (375px) dan desktop (1440px),
// ukur overflow horizontal level halaman + elemen penyebabnya, simpan screenshot.
//
// Pakai:
//   QA_BASE_URL=http://localhost:4180 node tools/mobile-audit.mjs [--profile adm] [--only /finance] [--out report/mobile-audit] [--no-desktop]
// Kredensial: QA_PASS_<PROFIL> dari env / testing/ui-e2e/.env.local (tidak pernah dicetak).
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { chromium } from 'playwright'

const here = path.dirname(fileURLToPath(import.meta.url))
const root = path.resolve(here, '..')
const args = process.argv.slice(2)
const opt = (name, def) => { const i = args.indexOf(`--${name}`); return i >= 0 ? args[i + 1] : def }
const flag = (name) => args.includes(`--${name}`)

for (const line of fs.existsSync(path.join(root, '.env.local')) ? fs.readFileSync(path.join(root, '.env.local'), 'utf8').split('\n') : []) {
  const m = line.match(/^([A-Z0-9_]+)=(.*)$/)
  if (m && !process.env[m[1]]) process.env[m[1]] = m[2]
}

const base = process.env.QA_BASE_URL || 'http://localhost:4180'
const profile = opt('profile', 'adm')
const only = opt('only', '')
const outDir = path.resolve(root, opt('out', 'report/mobile-audit'))
const desktop = !flag('no-desktop')
const username = (process.env[`QA_USER_${profile.toUpperCase()}`] || profile).toUpperCase()
const password = process.env[`QA_PASS_${profile.toUpperCase()}`]
if (!password) { console.error(`QA_PASS_${profile.toUpperCase()} belum di-set`); process.exit(2) }

fs.mkdirSync(path.join(outDir, 'hp'), { recursive: true })
if (desktop) fs.mkdirSync(path.join(outDir, 'desktop'), { recursive: true })

const browser = await chromium.launch()
const ctx = await browser.newContext({ baseURL: base, viewport: { width: 375, height: 812 }, deviceScaleFactor: 1, isMobile: true, hasTouch: true })
const page = await ctx.newPage()
const consoleErrors = []
page.on('console', (m) => { if (m.type() === 'error') consoleErrors.push(m.text()) })

await page.goto('/login')
await page.getByLabel('Username').fill(username)
await page.getByLabel('Password', { exact: true }).fill(password)
await page.getByRole('button', { name: 'Masuk', exact: true }).click()
await page.waitForURL((u) => !u.pathname.startsWith('/login'), { timeout: 30000 })
// Tutup dialog tawaran pasca-login bila ada.
await page.keyboard.press('Escape').catch(() => {})

const routes = await page.evaluate(() => {
  const app = document.querySelector('#app').__vue_app__
  const router = app.config.globalProperties.$router
  return router.getRoutes()
    .filter((r) => !r.path.includes(':') && !r.path.includes('*') && !r.redirect)
    .filter((r) => !['/login', '/no-tenant'].includes(r.path))
    .map((r) => ({ path: r.path, name: String(r.name ?? ''), menu_key: r.meta?.menu_key ?? null, title: r.meta?.title ?? '' }))
})
const selected = routes.filter((r) => !only || r.path.startsWith(only)).sort((a, b) => a.path.localeCompare(b.path))

const measure = () => {
  const vw = window.innerWidth
  const main = document.querySelector('main') || document.body
  const docOverflow = Math.max(0, document.documentElement.scrollWidth - vw, main.scrollWidth - main.clientWidth)
  const describe = (el) => {
    const cls = (el.getAttribute('class') || '').split(/\s+/).filter(Boolean).slice(0, 4).join('.')
    const label = (el.getAttribute('aria-label') || el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 30)
    return `${el.tagName.toLowerCase()}${cls ? '.' + cls : ''}${label ? ` "${label}"` : ''}`
  }
  // Ancestor terdekat yang membatasi lebar (overflow != visible) di dalam main atau main itu sendiri.
  const clipper = (el) => {
    for (let a = el.parentElement; a; a = a.parentElement) {
      const ox = getComputedStyle(a).overflowX
      if (ox !== 'visible') return { el: a, scrolls: ox === 'auto' || ox === 'scroll' }
      if (a === main) return { el: main, scrolls: false }
    }
    return null
  }
  const visible = (el) => {
    const st = getComputedStyle(el)
    const r = el.getBoundingClientRect()
    return st.visibility !== 'hidden' && st.display !== 'none' && r.width > 0 && r.height > 0
  }
  const cut = []         // konten terpotong (container overflow hidden / main / viewport)
  const nontableScroll = [] // area geser horizontal yang tidak membungkus tabel
  const interactive = 'button, a, input, select, textarea, [role="button"], [role="combobox"], label, span, p, h1, h2, h3, td, th, div'
  for (const el of main.querySelectorAll(interactive)) {
    if (!visible(el)) continue
    const r = el.getBoundingClientRect()
    const c = clipper(el)
    if (!c || c.scrolls) continue
    const cr = c.el === main ? { left: 0, right: Math.min(vw, main.getBoundingClientRect().right) } : c.el.getBoundingClientRect()
    if (r.right > cr.right + 2 || r.left < cr.left - 2) {
      // laporkan hanya elemen terluar yang terpotong
      const p = el.parentElement
      if (p && p !== c.el) {
        const pr = p.getBoundingClientRect()
        if (pr.right > cr.right + 2 || pr.left < cr.left - 2) continue
      }
      if (cut.length < 6) cut.push({ el: describe(el), over: Math.round(Math.max(r.right - cr.right, cr.left - r.left)) })
    }
  }
  for (const el of main.querySelectorAll('*')) {
    const ox = getComputedStyle(el).overflowX
    if ((ox === 'auto' || ox === 'scroll') && el.scrollWidth > el.clientWidth + 2 && !el.querySelector('table') && el.tagName !== 'TABLE') {
      if (nontableScroll.length < 4) nontableScroll.push({ el: describe(el), extra: el.scrollWidth - el.clientWidth })
    }
  }
  const tables = [...main.querySelectorAll('table')].map((t) => {
    const w = t.parentElement
    return { width: Math.round(t.getBoundingClientRect().width), container: Math.round(w.clientWidth) }
  })
  const text = (main.innerText || '').slice(0, 400)
  const denied = /akses ditolak|access denied|tidak memiliki akses|forbidden/i.test(text)
  return { docOverflow, offenders: cut, nontableScroll, denied, tables: tables.length, wideTables: tables.filter((t) => t.width > t.container + 2).length }
}

const results = []
for (const [i, r] of selected.entries()) {
  consoleErrors.length = 0
  const slug = r.path.replace(/^\//, '').replace(/\//g, '__') || 'root'
  const item = { ...r }
  try {
    await page.setViewportSize({ width: 375, height: 812 })
    await page.goto(r.path, { waitUntil: 'networkidle', timeout: 30000 })
    await page.waitForTimeout(400)
    Object.assign(item, await page.evaluate(measure))
    item.finalPath = new URL(page.url()).pathname
    await page.screenshot({ path: path.join(outDir, 'hp', `${slug}.png`), fullPage: true })
    if (desktop) {
      await page.setViewportSize({ width: 1440, height: 900 })
      await page.waitForTimeout(300)
      await page.screenshot({ path: path.join(outDir, 'desktop', `${slug}.png`), fullPage: true })
    }
  } catch (e) {
    item.error = String(e.message || e).split('\n')[0]
  }
  item.consoleErrors = consoleErrors.filter((t) => !/favicon|401/.test(t)).slice(0, 3)
  results.push(item)
  const issues = item.error ? 0 : (item.docOverflow > 0) + (item.offenders?.length || 0) + (item.nontableScroll?.length || 0)
  item.issues = issues
  const flagTxt = item.error ? 'ERROR' : item.denied ? 'DENIED' : issues ? `ISSUES ${issues}` : 'ok'
  console.log(`[${i + 1}/${selected.length}] ${flagTxt.padEnd(14)} ${r.path}`)
}
await browser.close()

fs.writeFileSync(path.join(outDir, 'results.json'), JSON.stringify({ base, profile: username, at: new Date().toISOString(), results }, null, 2))
const bad = results.filter((r) => !r.error && !r.denied && r.issues > 0)
const cell = (xs, f) => (xs || []).map(f).join('<br>') || '—'
const md = [
  `# Audit HP (375px) — ${new Date().toISOString().slice(0, 10)}`,
  '',
  `Base: ${base} · profil: ${username} · route: ${results.length} · bermasalah: ${bad.length} · ditolak: ${results.filter((r) => r.denied).length} · error: ${results.filter((r) => r.error).length} · tabel lebar (geser): ${results.filter((r) => r.wideTables).length} route`,
  '',
  '| Route | Overflow halaman | Terpotong (elemen terluar) | Geser non-tabel |',
  '|---|---|---|---|',
  ...bad.sort((a, b) => a.path.localeCompare(b.path)).map((r) => `| \`${r.path}\` | ${r.docOverflow || '—'} | ${cell(r.offenders, (o) => `\`${o.el}\` +${o.over}px`)} | ${cell(r.nontableScroll, (o) => `\`${o.el}\` +${o.extra}px`)} |`),
]
fs.writeFileSync(path.join(outDir, 'summary.md'), md.join('\n') + '\n')
console.log(`\n${bad.length} route bermasalah dari ${results.length}. Ringkasan: ${path.relative(process.cwd(), path.join(outDir, 'summary.md'))}`)
