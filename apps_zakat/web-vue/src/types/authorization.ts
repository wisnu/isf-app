export interface SubmissionItem {
  product_id?: number | null
  product_name?: string | null
  account_no?: string | null
  ashnaf?: string | null
  fund_entity?: number | null
  percentage_of_amil?: number | null
  description?: string | null
  amount?: number | string | null
  [key: string]: unknown
}

export interface ApprovalLogEntry {
  level: number
  authorizer_id: string
  status: 'APPROVED' | 'REJECTED'
  notes: string | null
  logged_at: string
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
