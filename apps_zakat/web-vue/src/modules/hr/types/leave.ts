// Kontrak respons /api/hr/leave/* (lihat docstring api-python leave/router.py & leave/service.py).
// `actor_user_id` TIDAK dikirim klien: BFF menimpanya dari session.

export type LeaveType = 'R' | 'M' | 'P'

export const LEAVE_TYPE_LABEL: Record<LeaveType, string> = {
  R: 'Cuti Tahunan',
  M: 'Cuti Melahirkan',
  P: 'Izin',
}

export const PERMIT_LABEL: Record<number, string> = {
  0: 'Pernikahan Karyawan',
  1: 'Pernikahan Anak',
  2: 'Kematian',
  3: 'Musibah',
  4: 'Istri Melahirkan',
  5: 'Khitanan Anak',
  6: 'Ibadah Haji',
  7: 'Ibadah Umroh',
  8: 'Lainnya',
}

export const PERMIT_UMROH = 7

// Status pengajuan: application_status B=baru, S=disetujui (review), T=ditolak.
// offwork_status: B=belum diaktivasi, A/K=sudah diaktivasi.
export type ApplicationStatus = 'B' | 'S' | 'T'

export const APPLICATION_STATUS_LABEL: Record<string, string> = {
  B: 'Menunggu Tinjauan',
  S: 'Menunggu Aktivasi',
  T: 'Ditolak',
  A: 'Diaktivasi',
  K: 'Diaktivasi',
}

export type LeaveStage = 'pending_review' | 'pending_activation' | 'history' | 'mine'

export interface QuotaRow {
  employee_id: string
  full_name: string
  branch_code: string | null
  current_year: string
  previous_year_plafond: number
  current_year_plafond: number
  is_previous_allowance_taken: 'T' | 'F'
  previous_allowance_date: string | null
  is_current_allowance_taken: 'T' | 'F'
  current_allowance_date: string | null
  is_cuti_besar: boolean
  cuti_besar_begin: string | null
  entry_date: string | null
}

export interface QuotaListResponse {
  rows: QuotaRow[]
  pagination: { page: number; page_size: number; total: number; total_pages: number }
}

export interface MyQuotaResponse {
  employee_id: string
  has_quota: boolean
  current_year: string | null
  previous_year_plafond: number
  current_year_plafond: number
  balance: number
}

export interface RequestRow {
  offwork_id: number
  employee_id: string
  full_name: string
  branch_code: string | null
  leave_type: LeaveType
  application_date: string
  offwork_begin: string
  offwork_end: string
  interval_day: number
  application_status: string
  offwork_status: string
}

export interface RequestDetail extends RequestRow {
  offwork_address: string | null
  rejection_reason: string | null
  requested_by: string | null
  reviewed_by: string | null
  reviewed_at: string | null
  activated_by: string | null
  activated_at: string | null
  subtype: {
    offwork_year?: string
    is_allowance_taken?: 'T' | 'F'
    note?: string | null
    maternity_type?: 'M' | 'K'
    children?: number
    estimate_date?: string | null
    permit_description?: number
    description?: string | null
  }
  balance: { previous_year_plafond: number; current_year_plafond: number; total: number }
}

export interface RequestListResponse {
  rows: RequestRow[]
  pagination: { page: number; page_size: number; total: number; total_pages: number }
}

export interface ReviewResponse {
  offwork_id: number
  application_status: 'S' | 'T'
  offwork_status: string
}

export interface ActivateResponse {
  offwork_id: number
  activated: boolean
  deducted_days: number
  attendance_days_created: number
  attendance_conflict_dates: string[]
}

export interface YearRolloverResponse {
  year: string
  new_year: string
  rolled: number
  skipped: number
  already_done: boolean
}
