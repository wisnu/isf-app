/**
 * Kontrak `payload._display` (v1) — label tampilan yang di-resolve SERVER saat submit.
 *
 * api-python `save_and_submit` / submit ulang memanggil display-resolver per entity_type dan
 * menulis `payload._display` (nilai kiriman klien selalu dibuang). Dispatcher mengabaikannya.
 *
 *   _display = {
 *     v: 1,
 *     resolved_at: '2026-12-18T10:00:00+07:00',
 *     labels: {
 *       account:      { '<accountno>': '<nama>' },      // COA / financialaccount (produk, sumber dana, GL)
 *       cash_account: { '<cashaccountno>': '<nama>' },  // rekening kas/bank (payment/source/dest)
 *       product:      { '<product_id>': '<nama>' },
 *       donor:        { '<donor_id>': '<nama>' },
 *       employee:     { '<employee_id>': '<nama>' },
 *       debtor:       { '<debtor_id>': '<nama>' },
 *       budget:       { '<budget_id>': '<kode — nama>' },
 *       branch:       { '<branch_code>': '<nama>' },
 *     },
 *   }
 *
 * Semua key berupa string. Kode yang tidak ter-resolve tidak dimuat → tampilkan kodenya saja.
 * Submission lama (tanpa `_display`) tetap harus terbaca (degrade ke kode).
 *
 * KEAMANAN: untuk verifikasi otorisator, label dari `_display` (server) lebih diutamakan daripada
 * nama kiriman klien di payload (mis. `account_name` transaksi_umum). Bila keduanya ada dan berbeda,
 * renderer menandai baris tersebut (lihat `nameMismatch`).
 */
export type DisplayNamespace =
  | 'account' | 'cash_account' | 'product' | 'donor'
  | 'employee' | 'debtor' | 'budget' | 'branch'

export interface PayloadDisplay {
  v: number
  resolved_at?: string
  labels: Partial<Record<DisplayNamespace, Record<string, string>>>
}

export function getDisplay(payload: Record<string, unknown> | null | undefined): PayloadDisplay | null {
  const d = payload?._display as PayloadDisplay | undefined
  return d && typeof d === 'object' && d.labels && typeof d.labels === 'object' ? d : null
}

/** Nama hasil resolve server untuk `code`, atau null bila tidak ada. */
export function labelOf(
  payload: Record<string, unknown> | null | undefined,
  ns: DisplayNamespace,
  code: unknown,
): string | null {
  if (code === null || code === undefined || code === '') return null
  return getDisplay(payload)?.labels?.[ns]?.[String(code)] ?? null
}

/** "kode — nama" bila nama ter-resolve; kode saja bila tidak; '—' bila kosong. */
export function codeWithLabel(
  payload: Record<string, unknown> | null | undefined,
  ns: DisplayNamespace,
  code: unknown,
  clientName?: unknown,
): string {
  if (code === null || code === undefined || code === '') return '—'
  const name = labelOf(payload, ns, code) ?? (clientName ? String(clientName) : null)
  return name ? `${code} — ${name}` : String(code)
}

/** True bila nama kiriman klien berbeda dari nama hasil resolve server (indikasi data tidak konsisten). */
export function nameMismatch(
  payload: Record<string, unknown> | null | undefined,
  ns: DisplayNamespace,
  code: unknown,
  clientName: unknown,
): boolean {
  const server = labelOf(payload, ns, code)
  if (!server || clientName === null || clientName === undefined || clientName === '') return false
  return server.trim().toUpperCase() !== String(clientName).trim().toUpperCase()
}

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })
export const fmtRp = (n: unknown): string => 'Rp ' + idr.format(Number(n) || 0)
export const show = (v: unknown): string => (v === null || v === undefined || v === '' ? '—' : String(v))

export const PAYMENT_TYPE: Readonly<Record<string, string>> = { K: 'Kas Kecil', C: 'Kas Cabang', B: 'Bank', A: 'Aset/GL' }
export const FUND_ENTITY: Readonly<Record<number, string>> = { 1: 'Zakat', 2: 'Infaq', 3: 'Wakaf', 4: 'Amil', 5: 'Non-Halal' }
export const MUTATION: Readonly<Record<string, string>> = { D: 'Debit', C: 'Kredit' }

export const ASHNAF: Readonly<Record<string, string>> = {
  F: 'Fakir', M: 'Miskin', U: 'Mualaf', H: 'Riqab', R: 'Riqab', G: 'Gharimin',
  S: 'Fisabilillah', I: 'Ibnu Sabil', A: 'Amil', L: 'Lainnya',
}
