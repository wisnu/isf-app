// Kontrak respons /api/hr/attendance/* (lihat docstring api-python attendance/router.py).
// Field nama mengikuti JSON persis; tanpa field nominal rupiah (lembur/makan malam hanya metrik jam & flag).

export type AttendanceStatus = 'H' | 'I' | 'S' | 'A' | 'C' | 'T'

export const ATTENDANCE_STATUS_LABEL: Record<AttendanceStatus, string> = {
  H: 'Hadir',
  I: 'Izin',
  S: 'Sakit',
  A: 'Alpa',
  C: 'Cuti',
  T: 'Tidak Efektif',
}

export const ATTENDANCE_STATUS_OPTIONS: { value: AttendanceStatus; label: string }[] = (
  ['H', 'I', 'S', 'A', 'C', 'T'] as AttendanceStatus[]
).map((value) => ({ value, label: ATTENDANCE_STATUS_LABEL[value] }))

export interface AttendanceRow {
  attendance_id: number
  employee_id: string
  full_name: string
  work_unit_name: string | null
  position_name: string | null
  branch_code: string | null
  attendance_date: string // YYYY-MM-DD
  attendance_status: AttendanceStatus
  arrival_status: string | null
  attendance_symbol: string | null
  arrive_time: string | null // HH:MM
  return_time: string | null // HH:MM
  late_minutes: number
  overtime_hours: number
  work_hours: number | null
  meal_night: boolean
}

export interface AttendanceDetail extends AttendanceRow {
  notes?: string | null // hanya untuk HRD (BFF/API membuangnya untuk non-HR)
}

export interface AttendanceSummaryRow {
  employee_id: string
  full_name: string
  total_days: number
  present_count: number
  leave_count: number
  permit_count: number
  sick_count: number
  absent_count: number
  ineffective_count: number
  late_days: number
  late_minutes_total: number
  overtime_hours_total: number
  meal_night_days: number
}

export interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface AttendanceListResponse {
  rows: AttendanceRow[]
  summary_by_employee: AttendanceSummaryRow[]
  pagination: Pagination
}

export interface TodayResponse {
  attendance_date: string
  attendance_id: number | null
  attendance_status: AttendanceStatus | null
  arrival_status: string | null
  arrive_time: string | null
  return_time: string | null
  work_hours: number | null
  can_clock_in: boolean
  can_clock_out: boolean
}

export interface ClockResponse {
  attendance_id: number
  attendance_date: string
  attendance_status: AttendanceStatus
  arrival_status: string | null
  arrive_time: string | null
  return_time: string | null
  work_hours: number | null
}

export interface EmployeeLookupRow {
  employee_id: string
  full_name: string
  position_name: string | null
  work_unit_name: string | null
  branch_code: string | null
}

export interface SymbolRow {
  symbol: string
  description: string | null
  attendance_status: AttendanceStatus
}

export interface ImportPreviewRow {
  line: number
  attendance_date: string
  attendance_status: AttendanceStatus
  attendance_symbol: string
  arrival_status: string | null
  arrive_time: string | null
  return_time: string | null
  late_minutes: number
  overtime_minutes: number
}

export interface ImportInvalidRow {
  line: number
  attendance_date: string | null
  reason: string
}

export interface ImportPreviewResponse {
  preview_token: string | null
  employee: { employee_id: string; full_name: string }
  summary: { total_rows: number; valid_rows: number; invalid_rows: number }
  rows: ImportPreviewRow[]
  invalid_rows: ImportInvalidRow[]
}

export interface ImportCommitResponse {
  succeeded_count: number
  failed_count: number
  succeeded: { attendance_id: number; attendance_date: string; attendance_status: AttendanceStatus }[]
  failed: { attendance_date: string; reason: string }[]
}

export interface AttendanceRecapRow {
  employee_id: string
  full_name: string
  work_unit_id: string | null
  work_unit_name: string | null
  position_name: string | null
  branch_code: string | null
  present_count: number
  leave_count: number
  permit_count: number
  sick_count: number
  ineffective_count: number
  absent_count: number
  total_overtime_hours: number
  total_days: number
}

export interface AttendanceRecapResponse {
  rows: AttendanceRecapRow[]
  pagination: Pagination
}
