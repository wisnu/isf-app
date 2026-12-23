export interface ApprovalLogEntry {
  level: number
  authorizer_id: string
  status: 'APPROVED' | 'REJECTED'
  notes: string | null
  logged_at: string
}

/** BFF Wakaf mensyaratkan aksi edit pada menu monitoring untuk semua checker. */
export function canDecideSubmission(menuActions: Record<string, string[]>): boolean {
  return (menuActions['finance.monitoring.authorization'] ?? []).includes('edit')
}

export type SubmissionStatus = 'DRAFT' | 'PENDING' | 'PROCESSING' | 'AUTHORIZED' | 'REJECTED'

export interface SubmissionRow {
  id: number
  entity_type: string
  entity_label: string
  branch_code: string
  payload: Record<string, unknown>
  status: SubmissionStatus
  level_current: number
  level_required: number
  submitted_by: string
  submitted_at: string | null
  approval_log: ApprovalLogEntry[]
  dispatch_error?: string | null
  /** Diisi atomik tepat sebelum dispatcher dipanggil (S14). */
  dispatch_started_at?: string | null
  /** Diisi setelah dispatcher sukses; terisi → tidak pernah didispatch ulang. */
  dispatched_at?: string | null
}

/** Penanda sweeper api-python (`MANUAL_CHECK_MARKER`) untuk PROCESSING yang hasil postingnya tak diketahui. */
export const MANUAL_CHECK_MARKER = 'PERLU_CEK_MANUAL'

type ManualCheckRow = Pick<SubmissionRow, 'status' | 'dispatch_error'>

/**
 * PROCESSING + dispatch_error berawalan PERLU_CEK_MANUAL: dispatcher sudah dimulai tetapi
 * tidak tercatat selesai. Status ini tidak akan berubah sendiri (butuh recovery manual).
 */
export function needsManualCheck(row: ManualCheckRow | null | undefined): boolean {
  return !!row && row.status === 'PROCESSING'
    && typeof row.dispatch_error === 'string'
    && row.dispatch_error.startsWith(MANUAL_CHECK_MARKER)
}

/** PROCESSING yang masih mungkin selesai sendiri (dispatcher/sweeper) → layak di-auto-refresh. */
export function isActivelyProcessing(row: ManualCheckRow | null | undefined): boolean {
  return !!row && row.status === 'PROCESSING' && !needsManualCheck(row)
}

/** Parse payload submission (bisa objek atau string JSON dari api-python). */
export function parsePayload(payload: unknown): Record<string, unknown> {
  if (typeof payload === 'string') {
    try {
      const parsed: unknown = JSON.parse(payload)
      return parsed && typeof parsed === 'object' ? (parsed as Record<string, unknown>) : {}
    } catch {
      return {}
    }
  }
  return payload && typeof payload === 'object' ? (payload as Record<string, unknown>) : {}
}

/** Entity type yang dikenal portal wakaf (untuk filter & label). */
export const ENTITY_TYPE_OPTIONS: { label: string; value: string | null }[] = [
  { label: 'Semua Jenis', value: null },
  { label: 'Pemilik Anggaran', value: 'budget_owner' },
]

export const ACTION_LABEL: Record<string, string> = {
  create: 'Tambah',
  edit: 'Ubah',
  delete: 'Hapus',
}

export const ACTION_BADGE_CLASS: Record<string, string> = {
  create: 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300',
  edit: 'bg-amber-100 dark:bg-amber-500/20 text-amber-700 dark:text-amber-300',
  delete: 'bg-red-100 dark:bg-red-500/20 text-red-700 dark:text-red-300',
}

/** Ringkasan satu baris untuk tabel (teks polos). Entity tanpa aturan → '—'. */
export function summaryText(row: Pick<SubmissionRow, 'entity_type' | 'payload'>): string {
  const p = parsePayload(row.payload)
  if (row.entity_type === 'budget_owner') {
    const before = p.before && typeof p.before === 'object' ? (p.before as Record<string, unknown>) : {}
    const code = p.owner_code ?? before.owner_code
    const name = p.owner_name ?? before.owner_name
    const text = [code, name].filter((x) => x !== null && x !== undefined && x !== '').join(' — ')
    return text || '—'
  }
  return String(p.description ?? p.filename ?? p.period_name ?? '—')
}
