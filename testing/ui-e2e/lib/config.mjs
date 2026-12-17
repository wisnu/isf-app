// Konfigurasi QA browser. Prioritas: CLI > env (QA_*) > qa.config.json > default.
// Cross-platform: semua path lewat node:path / fileURLToPath.
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

const ENUMS = {
  browser: ['chromium', 'firefox', 'webkit'],
  screenshot: ['off', 'on-failure', 'always'],
  video: ['off', 'on-failure', 'always'],
  trace: ['off', 'on', 'on-failure', 'on-first-retry'],
}

const DEFAULTS = {
  baseUrl: 'https://isf-zakat.ekyqmp.easypanel.host/',
  headed: false,
  slowMo: 0,
  browser: 'chromium',
  viewport: { width: 1440, height: 900 },
  timeouts: { test: 90000, action: 15000, navigation: 30000, expect: 10000 },
  retries: 0,
  workers: 1,
  screenshot: 'on-failure',
  video: 'off',
  trace: 'off',
  outputDir: 'report',
  allowWrite: false,
  locale: 'id-ID',
  timezoneId: 'Asia/Jakarta',
  ignoreHTTPSErrors: false,
  launchArgs: [],
  ignoreConsole: ['favicon'],
  blockedHosts: [],
  users: {},
  data: {},
}

const bool = (v) => ['1', 'true', 'yes', 'on'].includes(String(v).toLowerCase())
const int = (v) => Number.parseInt(v, 10)

/** Parse isi file .env sederhana (KEY=VALUE, # komentar, kutip opsional). */
export function parseEnv(text) {
  const out = {}
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trim()
    if (!line || line.startsWith('#')) continue
    const eq = line.indexOf('=')
    if (eq < 1) continue
    const key = line.slice(0, eq).trim()
    let val = line.slice(eq + 1).trim()
    if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) val = val.slice(1, -1)
    out[key] = val
  }
  return out
}

/** Muat .env.local ke process.env (tidak menimpa variabel yang sudah ada). */
export function loadEnvLocal(env = process.env) {
  const file = path.join(ROOT, '.env.local')
  if (!fs.existsSync(file)) return
  for (const [k, v] of Object.entries(parseEnv(fs.readFileSync(file, 'utf8')))) {
    if (env[k] === undefined || env[k] === '') env[k] = v
  }
}

function readJson(file) {
  try {
    return JSON.parse(fs.readFileSync(file, 'utf8'))
  } catch (e) {
    if (e.code === 'ENOENT') return {}
    throw new Error(`Gagal membaca ${file}: ${e.message}`)
  }
}

function deepMerge(base, over) {
  const out = { ...base }
  for (const [k, v] of Object.entries(over ?? {})) {
    out[k] = v && typeof v === 'object' && !Array.isArray(v) && typeof base[k] === 'object' && !Array.isArray(base[k])
      ? deepMerge(base[k], v) : v
  }
  return out
}

function parseViewport(v) {
  if (typeof v === 'object') return v
  const m = /^(\d+)x(\d+)$/i.exec(String(v))
  if (!m) throw new Error(`viewport harus WIDTHxHEIGHT (mis. 1366x768), dapat: ${v}`)
  return { width: int(m[1]), height: int(m[2]) }
}

const ENV_MAP = {
  QA_BASE_URL: ['baseUrl', String],
  QA_HEADED: ['headed', bool],
  QA_SLOWMO: ['slowMo', int],
  QA_BROWSER: ['browser', String],
  QA_VIEWPORT: ['viewport', parseViewport],
  QA_RETRIES: ['retries', int],
  QA_WORKERS: ['workers', int],
  QA_SCREENSHOT: ['screenshot', String],
  QA_VIDEO: ['video', String],
  QA_TRACE: ['trace', String],
  QA_OUTPUT_DIR: ['outputDir', String],
  QA_ALLOW_WRITE: ['allowWrite', bool],
  QA_TIMEOUT_TEST: ['timeouts.test', int],
  QA_TIMEOUT_ACTION: ['timeouts.action', int],
  QA_TIMEOUT_NAV: ['timeouts.navigation', int],
  QA_TIMEOUT_EXPECT: ['timeouts.expect', int],
}

function setPath(obj, dotted, value) {
  const parts = dotted.split('.')
  let o = obj
  for (const p of parts.slice(0, -1)) o = o[p] = { ...(o[p] ?? {}) }
  o[parts.at(-1)] = value
}

/**
 * @param {{cli?: object, env?: object, configFile?: string}} opts
 * cli memakai kunci yang sama dengan config (mis. {headed:true, 'timeouts.test':5000}).
 */
export function loadConfig({ cli = {}, env = process.env, configFile } = {}) {
  const file = configFile ? path.resolve(configFile) : path.join(ROOT, 'qa.config.json')
  let cfg = deepMerge(DEFAULTS, readJson(file))

  const fromEnv = {}
  for (const [name, [key, conv]] of Object.entries(ENV_MAP)) {
    if (env[name] !== undefined && env[name] !== '') setPath(fromEnv, key, conv(env[name]))
  }
  cfg = deepMerge(cfg, fromEnv)

  const fromCli = {}
  for (const [key, val] of Object.entries(cli)) {
    if (val !== undefined) setPath(fromCli, key, key === 'viewport' ? parseViewport(val) : val)
  }
  cfg = deepMerge(cfg, fromCli)
  cfg.viewport = parseViewport(cfg.viewport)

  for (const [key, allowed] of Object.entries(ENUMS)) {
    if (!allowed.includes(cfg[key])) throw new Error(`Config "${key}" tidak valid: "${cfg[key]}" (pilihan: ${allowed.join(', ')})`)
  }
  for (const k of ['slowMo', 'retries', 'workers']) {
    if (!Number.isInteger(cfg[k]) || cfg[k] < 0) throw new Error(`Config "${k}" harus bilangan bulat >= 0`)
  }
  if (cfg.workers < 1) throw new Error('Config "workers" minimal 1')

  let url
  try { url = new URL(cfg.baseUrl) } catch { throw new Error(`baseUrl tidak valid: ${cfg.baseUrl}`) }
  if ((cfg.blockedHosts ?? []).some((h) => h.toLowerCase() === url.hostname.toLowerCase())) {
    throw new Error(`baseUrl ${url.hostname} diblokir (host produksi). Pakai URL dev/lokal.`)
  }

  cfg.outputDirAbs = path.isAbsolute(cfg.outputDir) ? cfg.outputDir : path.join(ROOT, cfg.outputDir)
  cfg.authDirAbs = path.join(ROOT, '.auth')
  return cfg
}

/** Opsi launch browser (dipakai playwright.config & dry-run). */
export function launchOptions(cfg) {
  return { headless: !cfg.headed, slowMo: cfg.slowMo, args: cfg.launchArgs }
}

const envName = (profile) => String(profile).toUpperCase().replace(/[^A-Z0-9]/g, '_')

/** Kredensial profil: username dari env/config, password HANYA dari env (QA_PASS_<PROFIL>). */
export function credentialsFor(cfg, profile, env = process.env) {
  const key = envName(profile)
  const username = env[`QA_USER_${key}`] || cfg.users?.[String(profile).toLowerCase()] || String(profile).toUpperCase()
  const password = env[`QA_PASS_${key}`] || null
  return { profile: String(profile).toLowerCase(), username, password, passEnv: `QA_PASS_${key}` }
}

/** Ringkasan config aman dicetak (tanpa secret). */
export function redact(cfg) {
  const { outputDirAbs, authDirAbs, ...rest } = cfg
  return rest
}
