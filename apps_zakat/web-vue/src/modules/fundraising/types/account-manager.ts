// [FUND-ZISAM] Tipe ZIS Account Manager (Internal = karyawan, Independen = eksternal).

export type AccountManagerKind = 'internal' | 'external'
export type AccountManagerMode = 'create' | 'view' | 'edit'
export type MarketerKind = 'C' | 'P' // C = Korporat, P = Personal

export interface AccountManagerRow {
  account_manager_id: number
  account_manager_code: string | null
  kind: AccountManagerKind
  name: string | null
  address: string | null
  mobile_phone: string | null
  employee_id: string | number | null
  supervisor_id: number | null
  supervisor_name: string | null
  marketer_kind: MarketerKind | null
  cp_name: string | null
  cp_phone: string | null
  join_date: string | null
  status: string | null
  branch_code: string | null
}

export interface AccountManagerTarget {
  target_id: number | null
  year: number
  target_amount: number | string
  realization_amount?: number | string | null
}

export interface AccountManagerDetail extends AccountManagerRow {
  targets: AccountManagerTarget[]
}

export interface AccountManagerListResponse {
  rows: AccountManagerRow[]
  pagination: { page: number; page_size: number; total: number; total_pages: number }
}

export interface AccountManagerPendingItem {
  submission_id: number
  status: string
  action: 'create' | 'edit' | string
  account_manager_id: number | null
  submitted_at: string | null
}

export interface EmployeeLookup {
  employee_id: string | number
  name: string | null
  address: string | null
  mobile_phone: string | null
  mobile_phone_valid: boolean
}

export interface SupervisorLookup {
  account_manager_id: number
  code: string | null
  name: string | null
  kind: AccountManagerKind
}

export interface AccountManagerSubmitResult {
  submission_id: number
  status: 'PENDING' | 'AUTHORIZED' | string
}

/** Nama untuk label UI dan kunci menu per kind. */
export const KIND_META: Record<AccountManagerKind, { title: string; menuKey: string; routePrefix: string }> = {
  internal: {
    title: 'ZIS Account Manager Internal',
    menuKey: 'fundraising.account-manager.internal',
    routePrefix: 'fundraising-account-manager-internal',
  },
  external: {
    title: 'ZIS Account Manager Independen',
    menuKey: 'fundraising.account-manager.external',
    routePrefix: 'fundraising-account-manager-external',
  },
}
