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

/**
 * Maker-checker: pembuat submission tidak boleh mengotorisasinya sendiri (guard api-python
 * `start_approve` → 403). Dipakai UI untuk memberi tahu lebih awal; backend tetap sumber kebenaran.
 * Menolak submission sendiri tetap diizinkan backend.
 */
export function isOwnSubmission(
  row: { submitted_by?: string | null } | null | undefined,
  username: string | null | undefined,
): boolean {
  const norm = (u: string | null | undefined) => (u ?? '').trim().toUpperCase()
  return !!row && !!norm(username) && norm(row.submitted_by) === norm(username)
}

export const OWN_SUBMISSION_HINT =
  'Anda pembuat submission ini — otorisasi harus dilakukan user yang berbeda (maker-checker)'

/** PROCESSING yang masih mungkin selesai sendiri (dispatcher/sweeper) → layak di-auto-refresh. */
export function isActivelyProcessing(row: ManualCheckRow | null | undefined): boolean {
  return !!row && row.status === 'PROCESSING' && !needsManualCheck(row)
}

// ── Gate approver per-entity (grup FUND-011 & perluasan HR/GA ADR-0003) ─────
/**
 * Entity yang hanya boleh diputuskan (otorisasi/tolak) oleh pemegang menu approver-nya.
 * Cermin `_ENTITY_APPROVER_MENU` di BFF monitoring.py (BFF + api-python yang menegakkan; ini
 * hanya untuk menyembunyikan aksi yang pasti ditolak). Entity yang tak terdaftar = cukup
 * menu monitoring (entity finance).
 *
 * Catatan ADR-0003 (O5): menu izin approver HR/GA (`hr.approval.employee`,
 * `hr.approval.payroll_param`, `generalaffair.approval.asset`) sudah disiapkan, sedangkan
 * pemetaan entity `hr_*` / `ga_asset_*` didaftarkan pada grup fitur masing-masing
 * (Grup 1, 5, 7/8) seiring pendaftaran di BFF `_ENTITY_APPROVER_MENU`.
 */
export const ENTITY_APPROVER_MENU: Readonly<Record<string, string>> = {
  donor_individual: 'fundraising.approval.master',
  donor_corporate: 'fundraising.approval.master',
  zisam_internal: 'fundraising.approval.master', // [FUND-ZISAM]
  zisam_external: 'fundraising.approval.master', // [FUND-ZISAM]
  // [FUND-MIGRATION 009] approver Target Penghimpunan = SPVADM
  collection_target: 'fundraising.approval.target',
  // [GA-ASSET] approver Depresiasi & Mutasi Aset Tetap = SPVGA (ADR-0003 O2=A)
  ga_asset_depreciation: 'generalaffair.approval.asset',
  ga_asset_mutation: 'generalaffair.approval.asset',
  // [HR-PAYROLL] approver Parameter Penggajian & Slip Gaji = SPVGA (ADR-0003)
  hr_payroll_param: 'hr.approval.payroll_param',
  hr_salary_slip: 'hr.approval.salary_slip',
  // [PERIODE-AKUNTANSI] approver = SPVACC, ADM
  accounting_year_create: 'finance.approval.accounting_period',
  accounting_day_update: 'finance.approval.accounting_period',
  // [TUTUP-BUKU] approver = ADM (pemegang finance.approval.closing); SPVACC hanya maker
  accounting_close_day: 'finance.approval.closing',
  accounting_backdate: 'finance.approval.closing',
}

/** True bila user boleh memutuskan submission `entityType` (`menuActions` = auth.menuActions). */
export function canDecideEntity(
  entityType: string | null | undefined,
  menuActions: Record<string, string[]>,
): boolean {
  const menuKey = entityType ? ENTITY_APPROVER_MENU[entityType] : undefined
  // Entity finance (tanpa menu approver): hanya approver finance (monitoring:edit).
  if (!menuKey) return (menuActions['finance.monitoring.authorization'] ?? []).includes('edit')
  return (menuActions[menuKey] ?? []).includes('edit')
}
