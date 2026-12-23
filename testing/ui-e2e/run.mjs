#!/usr/bin/env node
// CLI QA browser isf-app. Contoh: node run.mjs --list | --tag smoke | --scenario login-logout --headed
// Cross-platform (Windows/Linux/macOS): tanpa shell, semua lewat Node.
import fs from 'node:fs'
import { spawn } from 'node:child_process'
import { createRequire } from 'node:module'
import path from 'node:path'
import readline from 'node:readline'
import { ROOT, launchOptions, loadConfig, loadEnvLocal, redact, credentialsFor } from './lib/config.mjs'
import { discoverScenarios, formatList, selectScenarios } from './lib/scenarios.mjs'
import { finishRun, startRun } from './lib/db-changes.mjs'

const HELP = `QA browser isf-app (Playwright)

Pemakaian: node run.mjs [opsi]     atau     npm run qa -- [opsi]

Pemilihan skenario (digabung/union):
  --list                   tampilkan skenario, tag, deskripsi lalu keluar
  --scenario, -s a,b       jalankan skenario berdasarkan id
  --tag, -t smoke,report   jalankan skenario yang punya salah satu tag
  --all                    jalankan semua skenario
  (tanpa argumen di terminal interaktif → menu pilihan)

Konfigurasi (prioritas CLI > env QA_* > qa.config.json):
  --base-url URL           (QA_BASE_URL)
  --headed | --headless    tampilkan browser (QA_HEADED)
  --slowmo MS              jeda tiap aksi (QA_SLOWMO)
  --browser NAMA           chromium|firefox|webkit
  --viewport WxH           mis. 1366x768
  --retries N  --workers N  --timeout MS (timeout per skenario)
  --screenshot off|on-failure|always
  --video off|on-failure|always
  --trace off|on|on-failure|on-first-retry
  --output-dir DIR         default: report
  --user PROFIL=USERNAME   ganti username profil (mis. hadi=WISNU,adm=ADM2); password tetap dari QA_PASS_<PROFIL>
  --allow-write            izinkan skenario ber-tag "write"
  --config FILE            file config lain
  --dry-run                cetak config & launch options, tanpa menjalankan browser
  --show-report            buka laporan HTML terakhir
  --open-dashboard         buka dashboard setelah run (tanpa seleksi: dashboard terakhir)
  -h, --help
`

const BOOL = new Set(['list', 'all', 'headed', 'headless', 'allow-write', 'dry-run', 'show-report', 'open-dashboard', 'help', 'interactive'])
const VALUE = new Set(['scenario', 'tag', 'base-url', 'slowmo', 'browser', 'viewport', 'retries', 'workers', 'timeout',
  'screenshot', 'video', 'trace', 'output-dir', 'user', 'config'])
const SHORT = { s: 'scenario', t: 'tag', h: 'help', i: 'interactive' }

function parseArgs(argv) {
  const o = {}
  for (let i = 0; i < argv.length; i++) {
    let a = argv[i]
    if (!a.startsWith('-')) throw new Error(`Argumen tak dikenal: ${a}`)
    a = a.replace(/^--?/, '')
    let val
    const eq = a.indexOf('=')
    if (eq > 0) { val = a.slice(eq + 1); a = a.slice(0, eq) }
    a = SHORT[a] ?? a
    if (BOOL.has(a)) { o[a] = val === undefined ? true : !['false', '0'].includes(val); continue }
    if (!VALUE.has(a)) throw new Error(`Opsi tak dikenal: --${a} (lihat --help)`)
    if (val === undefined) val = argv[++i]
    if (val === undefined) throw new Error(`Opsi --${a} butuh nilai`)
    o[a] = val
  }
  return o
}

const csv = (v) => (v ? String(v).split(',').map((x) => x.trim()).filter(Boolean) : [])
const num = (v) => (v === undefined ? undefined : Number(v))

function cliToConfig(o) {
  return {
    baseUrl: o['base-url'],
    headed: o.headed ? true : o.headless ? false : undefined,
    slowMo: num(o.slowmo),
    browser: o.browser,
    viewport: o.viewport,
    retries: num(o.retries),
    workers: num(o.workers),
    'timeouts.test': num(o.timeout),
    screenshot: o.screenshot,
    video: o.video,
    trace: o.trace,
    outputDir: o['output-dir'],
    ...(o.user ? Object.fromEntries(csv(o.user).map((p) => { const [k, v] = p.split('='); if (!v) throw new Error(`--user harus PROFIL=USERNAME, dapat: ${p}`); return [`users.${k.toLowerCase()}`, v] })) : {}),
    allowWrite: o['allow-write'] ? true : undefined,
  }
}

/** Menu interaktif sederhana (readline, jalan di terminal Windows & Unix). */
async function pickInteractively(all) {
  console.log('\nPilih skenario:\n')
  all.forEach((s, i) => console.log(`  ${String(i + 1).padStart(2)}. ${s.meta.id.padEnd(26)} [${s.meta.tags.join(', ')}]  ${s.meta.title}`))
  console.log('\nKetik nomor (mis. 1,3 atau 2-4), "a" = semua, "t:smoke" = per tag, kosong = batal.')
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout })
  const answer = await new Promise((res) => rl.question('> ', res))
  rl.close()
  const ids = new Set()
  for (const part of answer.split(',').map((x) => x.trim()).filter(Boolean)) {
    if (part === 'a') all.forEach((s) => ids.add(s.meta.id))
    else if (part.startsWith('t:')) all.filter((s) => s.meta.tags.includes(part.slice(2))).forEach((s) => ids.add(s.meta.id))
    else {
      const m = /^(\d+)(?:-(\d+))?$/.exec(part)
      if (!m) throw new Error(`Input tidak dikenal: "${part}"`)
      for (let n = Number(m[1]); n <= Number(m[2] ?? m[1]); n++) if (all[n - 1]) ids.add(all[n - 1].meta.id)
    }
  }
  return [...ids]
}

function runPlaywright(args, env) {
  const require = createRequire(import.meta.url)
  const cli = path.join(path.dirname(require.resolve('@playwright/test/package.json')), 'cli.js')
  return new Promise((resolve) => {
    const child = spawn(process.execPath, [cli, ...args], { cwd: ROOT, env, stdio: 'inherit' })
    child.on('exit', (code, signal) => resolve(signal ? 1 : (code ?? 1)))
    child.on('error', (e) => { console.error(e.message); resolve(1) })
  })
}

function openDashboard(file) {
  if (!fs.existsSync(file)) {
    console.error(`Dashboard belum tersedia: ${file}`)
    return
  }
  const windows = process.platform === 'win32'
  const command = windows ? 'cmd.exe' : process.platform === 'darwin' ? 'open' : 'xdg-open'
  const args = windows ? ['/d', '/c', 'start', '""', '"%QA_DASHBOARD_FILE%"'] : [file]
  const child = spawn(command, args, {
    detached: true, stdio: 'ignore', windowsVerbatimArguments: windows,
    env: { ...process.env, QA_DASHBOARD_FILE: file },
  })
  child.on('error', (e) => console.error(`Gagal membuka dashboard: ${e.message}`))
  child.unref()
}

async function main() {
  const o = parseArgs(process.argv.slice(2))
  if (o.help) { console.log(HELP); return 0 }
  loadEnvLocal()
  const all = await discoverScenarios()

  if (o.list) {
    console.log(`Skenario tersedia (${all.length}):\n\n${formatList(all)}\n`)
    console.log('Tag "write" hanya jalan dengan --allow-write; "needs-fixture" butuh file di fixtures/.')
    return 0
  }

  const cfg = loadConfig({ cli: cliToConfig(o), configFile: o.config })

  if (o['show-report']) {
    return runPlaywright(['show-report', path.join(cfg.outputDirAbs, 'html')], process.env)
  }

  let ids
  const wanted = { all: o.all, scenario: csv(o.scenario), tag: csv(o.tag) }
  const dashboard = path.join(cfg.outputDirAbs, 'dashboard', 'index.html')
  if (o['open-dashboard'] && !o.interactive && !wanted.all && !wanted.scenario.length && !wanted.tag.length && !o['dry-run']) {
    openDashboard(dashboard)
    return fs.existsSync(dashboard) ? 0 : 1
  }
  if (wanted.all || wanted.scenario.length || wanted.tag.length) {
    const { selected, unknown } = selectScenarios(all, wanted)
    if (unknown.length) throw new Error(`Tidak ditemukan: ${unknown.join(', ')}. Cek dengan --list`)
    ids = selected.map((s) => s.meta.id)
  } else if (process.stdin.isTTY && process.stdout.isTTY) {
    ids = await pickInteractively(all)
  } else {
    console.error('Tidak ada skenario dipilih. Pakai --list, --scenario, --tag, atau --all.\n')
    console.error(HELP)
    return 2
  }
  if (!ids.length) { console.log('Tidak ada skenario dipilih.'); return 0 }

  const selected = all.filter((s) => ids.includes(s.meta.id))
  const profiles = [...new Set(selected.flatMap((s) => s.meta.users))]
  const summary = `Target : ${cfg.baseUrl}\nBrowser: ${cfg.browser} (${cfg.headed ? 'headed' : 'headless'}, slowMo=${cfg.slowMo})\nSkenario: ${ids.join(', ')}\nProfil : ${profiles.map((p) => { const c = credentialsFor(cfg, p); return `${p}=${c.username}${c.password ? '' : ' (password TIDAK diset)'}` }).join(', ') || '-'}`

  if (o['dry-run']) {
    console.log(summary)
    console.log('\nLaunch options:', JSON.stringify(launchOptions(cfg)))
    console.log('Config efektif:', JSON.stringify(redact(cfg), null, 2))
    return 0
  }

  console.log(summary)
  console.log(await startRun(cfg) + '\n')
  const env = { ...process.env, QA_RUN: JSON.stringify({ cfg, ids }) }
  const code = await runPlaywright(['test', '--config', path.join(ROOT, 'playwright.config.mjs')], env)
  const dbFile = await finishRun(cfg).catch((e) => { console.error(`Rekam perubahan DB gagal: ${e.message}`); return null })
  if (dbFile) console.log(`Perubahan data DB: ${dbFile}`)
  console.log(`\nLaporan HTML: ${path.join(cfg.outputDirAbs, 'html', 'index.html')}  (buka: npm run qa -- --show-report)`)
  console.log(`Dashboard: ${dashboard}  (buka: npm run qa:dashboard)`)
  if (o['open-dashboard']) openDashboard(dashboard)
  return code
}

main().then((c) => { process.exitCode = c }, (e) => { console.error(`Error: ${e.message}`); process.exitCode = 2 })
