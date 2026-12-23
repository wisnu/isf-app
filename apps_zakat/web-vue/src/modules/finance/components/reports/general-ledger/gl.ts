// Tipe + helper murni Buku Besar (#52 Fase 1). Tanpa efek samping → mudah diuji.

export interface GLAccountSummary {
  account_code: string
  account_name: string | null
  account_type: string
  opening_balance: number
  total_debit: number
  total_credit: number
  net: number
  closing_balance: number
  row_count: number
}

export interface GLSummaryPayload {
  begin: string
  end: string
  consolidated: boolean
  accounts: GLAccountSummary[]
  totals: { total_debit: number; total_credit: number; row_count: number; account_count: number }
}

export interface GLDetailRow {
  journal_date: string
  transactionno: string | null
  description: string | null
  subaccount: string | null
  lawan: string | null
  debit: number
  credit: number
  running_balance: number
  is_mirror: boolean
}

export interface GLDetailPayload {
  account: GLAccountSummary
  rows: GLDetailRow[]
  page: number
  page_size: number
  total: number
  page_opening_balance: number
}

/** Filter yang sudah diterapkan (cermin dari URL query). */
export interface GLFilters {
  begin: string
  end: string
  branch: string
  account: string
  page: number
  pageSize: number
  q: string
  month: string
  /** true = sembunyikan akun tanpa mutasi (query `idle=0`). */
  hideIdle: boolean
}

export const PAGE_SIZES = [25, 50, 100] as const
const ISO_RE = /^\d{4}-\d{2}-\d{2}$/
const MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/

export function isIsoDate(v: string): boolean {
  if (!ISO_RE.test(v)) return false
  const d = new Date(`${v}T00:00:00Z`)
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v
}

type RawQuery = Record<string, string | null | (string | null)[] | undefined>

function first(v: RawQuery[string]): string {
  const x = Array.isArray(v) ? v[0] : v
  return typeof x === 'string' ? x : ''
}

function posInt(v: string, fallback: number): number {
  const n = Number.parseInt(v, 10)
  return Number.isFinite(n) && n >= 1 ? n : fallback
}

/**
 * Parse URL query → filter. `null` bila begin/end tidak lengkap/invalid
 * (artinya: tampilkan empty state, jangan auto-load).
 * `lockedBranch` (user single-branch) menimpa `branch` dari URL.
 */
export function parseGlQuery(query: RawQuery, lockedBranch?: string): GLFilters | null {
  const begin = first(query.begin)
  const end = first(query.end)
  if (!isIsoDate(begin) || !isIsoDate(end) || begin > end) return null
  const size = posInt(first(query.page_size), 25)
  const month = first(query.month)
  return {
    begin,
    end,
    branch: lockedBranch ?? first(query.branch),
    account: first(query.account).trim(),
    page: posInt(first(query.page), 1),
    pageSize: (PAGE_SIZES as readonly number[]).includes(size) ? size : 25,
    q: first(query.q),
    month: MONTH_RE.test(month) && month.slice(0, 7) >= begin.slice(0, 7) && month.slice(0, 7) <= end.slice(0, 7) ? month : '',
    hideIdle: first(query.idle) === '0',
  }
}

/** Filter → URL query (nilai default tidak ditulis supaya URL pendek). */
export function buildGlQuery(f: GLFilters): Record<string, string> {
  const q: Record<string, string> = { begin: f.begin, end: f.end }
  if (f.branch) q.branch = f.branch
  if (f.hideIdle) q.idle = '0'
  if (f.account) {
    q.account = f.account
    if (f.page > 1) q.page = String(f.page)
    if (f.pageSize !== 25) q.page_size = String(f.pageSize)
    if (f.q.trim()) q.q = f.q.trim()
    if (f.month) q.month = f.month
  }
  return q
}

/** Kunci stabil untuk membandingkan dua filter (urutan key tetap). */
export function glKey(f: GLFilters): string {
  return JSON.stringify(buildGlQuery(f), Object.keys(buildGlQuery(f)).sort())
}

/** Kunci cache ringkasan (tanpa account/page/q/month). */
export function summaryKey(f: GLFilters): string {
  return [f.begin, f.end, f.branch, f.hideIdle ? '0' : '1'].join('|')
}

/** Query string untuk endpoint report (nilai kosong dilewati). */
export function reportParams(f: Pick<GLFilters, 'begin' | 'end' | 'branch'>, extra: Record<string, string | number | undefined> = {}): URLSearchParams {
  const p = new URLSearchParams({ begin: f.begin, end: f.end })
  if (f.branch) p.set('branch', f.branch)
  for (const [k, v] of Object.entries(extra)) {
    if (v !== undefined && v !== '') p.set(k, String(v))
  }
  return p
}

const MONTH_NAMES = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']

/** Opsi bulan dalam rentang [begin, end] → `{value:'YYYY-MM', label:'Maret 2026'}`. */
export function monthOptions(begin: string, end: string): { value: string; label: string }[] {
  if (!isIsoDate(begin) || !isIsoDate(end) || begin > end) return []
  let y = Number(begin.slice(0, 4))
  let m = Number(begin.slice(5, 7))
  const ey = Number(end.slice(0, 4))
  const em = Number(end.slice(5, 7))
  const out: { value: string; label: string }[] = []
  while ((y < ey || (y === ey && m <= em)) && out.length < 600) {
    out.push({ value: `${y}-${String(m).padStart(2, '0')}`, label: `${MONTH_NAMES[m - 1]} ${y}` })
    m += 1
    if (m > 12) { m = 1; y += 1 }
  }
  return out
}

/** Perkiraan kasar waktu export (ukur dev 2026-12-23, ±255 rb baris: CSV 13–29 dtk,
 *  xlsx 80–167 dtk): CSV ±1 dtk per 10 rb baris, xlsx ±1 dtk per 2 rb baris (minimal 1 dtk). */
export function estimateExportSeconds(rows: number, kind: 'xlsx' | 'csv' = 'csv'): number {
  return Math.max(1, Math.ceil(rows / (kind === 'xlsx' ? 2_000 : 10_000)))
}

export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds} detik`
  const m = Math.floor(seconds / 60)
  const s = seconds % 60
  return s ? `${m} menit ${s} detik` : `${m} menit`
}

/** Ambang saran CSV untuk data besar. */
export const CSV_SUGGEST_ROWS = 100_000

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 0 })
// `|| 0` membuang -0 (mis. -0,4 dibulatkan) agar tidak tampil "-0".
export const fmtAmount = (n: number | null | undefined): string => idr.format(Math.round(n ?? 0) || 0)
export const fmtCount = (n: number | null | undefined): string => idr.format(n ?? 0)

/** Nama file fallback (dipakai bila server tidak mengirim Content-Disposition). */
export function fallbackFilename(
  f: Pick<GLFilters, 'begin' | 'end' | 'branch'>,
  opts: { account?: string; summary?: boolean; ext: 'xlsx' | 'csv' },
): string {
  const compact = (d: string) => d.replaceAll('-', '')
  let n = `bukubesar-${f.branch || 'KONSOLIDASI'}-${compact(f.begin)}-${compact(f.end)}`
  if (opts.account) n += `-${opts.account}`
  if (opts.summary) n += '-ringkasan'
  return `${n}.${opts.ext}`
}
