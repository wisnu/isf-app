// Tipe & label domain Penggajian HR (kontrak Grup 7). Semua mutasi (kelompok/komponen/rencana/variabel/slip)
// TIDAK menulis langsung: BFF membungkusnya menjadi submission otorisasi → respons `{submission_id, status}`.

export interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

export interface SubmitResult {
  submission_id: number
  status: string
}

export const SUBMITTED_MESSAGE = 'Diajukan, menunggu otorisasi SPVGA'

export interface ParamGroupRow {
  parameter_group_id: string
  description: string
  item_count?: number | null
}

export type YesNo = 'T' | 'F'
export type Direction = 'M' | 'P' | 'M;P'
export type ItemType = 'F' | 'P' | 'R'
export type PeriodType = 'H' | 'B' | 'I'

export interface ParamItemRow {
  parameter_id: number
  parameter_group_id: string
  parameter_group_name?: string | null
  parameter_name: string
  description: Direction
  item_type: ItemType
  default_value: number | null
  period: PeriodType
  default_formula: string | null
  is_active: YesNo
}

export interface SchemeRow {
  scheme_id: number
  scheme_name: string
  position_id: string | null
  position_name?: string | null
  item_count?: number | null
  is_active: YesNo
}

export interface SchemeItem {
  item_id: number | null
  item_name: string
  description: Direction
  item_type: ItemType
  item_value: number | null
  formula: string | null
  is_active: YesNo
}

export interface SchemeDetail extends SchemeRow {
  items: SchemeItem[]
}

export interface VariableRow {
  code: string
  value: string | number | null
  description: string | null
}

export interface SlipRow {
  salary_history_id: number
  employee_id: string
  employee_name: string | null
  work_unit: string | null
  position: string | null
  month_period: number
  year_period: number
  scheme_name: string | null
  net_salary: number
  received_date: string | null
}

export interface SlipItem {
  salary_item_scheme_id: number
  item_name: string
  direction: Direction
  item_value: number
  is_active?: YesNo
}

export interface SlipTotals {
  gross_total: number
  deduction_total: number
  net_salary: number
}

export interface SlipDetail extends SlipRow {
  description: string | null
  branch_code: string | null
  account_no_masked: string | null
  income_items: SlipItem[]
  deduction_items: SlipItem[]
  totals: SlipTotals
  created_by: string | null
  approved_by: string | null
}

export interface SlipPreview {
  income_items: SlipItem[]
  deduction_items: SlipItem[]
  totals: SlipTotals
  variables: Record<string, number | string | null>
}

export interface RecapRow {
  salary_history_id: number
  employee_id: string
  employee_name: string | null
  position_name: string | null
  work_unit_name: string | null
  branch_code: string | null
  basic_salary: number
  attendance_allowance: number
  dplk_allowance: number
  phone_allowance: number
  overtime_pay: number
  meal_allowance: number
  jamsostek_allowance: number
  other_income: number
  gross_salary: number
  dplk_deduction: number
  jamsostek_deduction: number
  qardhul_hasan_deduction: number
  tax_deduction: number
  other_deduction: number
  total_deduction: number
  net_salary: number
}

export const MONTH_NAMES = [
  'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni',
  'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember',
]

export function monthName(m: number | null | undefined): string {
  return m && m >= 1 && m <= 12 ? MONTH_NAMES[m - 1] : '—'
}

export function directionLabel(d: string | null | undefined): string {
  switch (d) {
    case 'M': return 'Pendapatan'
    case 'P': return 'Potongan'
    case 'M;P': return 'Pendapatan & Potongan'
    default: return '—'
  }
}

export function itemTypeLabel(t: string | null | undefined): string {
  switch (t) {
    case 'F': return 'Tetap'
    case 'P': return 'Persen'
    case 'R': return 'Rumus'
    default: return '—'
  }
}

export function periodLabel(p: string | null | undefined): string {
  switch (p) {
    case 'H': return 'Harian'
    case 'B': return 'Bulanan'
    case 'I': return 'Insidentil'
    default: return '—'
  }
}

/** Variabel yang boleh dipakai di rumus (kontrak §3). `Rb` = sufiks ribuan (40Rb = 40.000). */
export const FORMULA_VARIABLES: { name: string; hint: string }[] = [
  { name: 'GP', hint: 'Gaji pokok karyawan' },
  { name: 'HE', hint: 'Jumlah hari efektif hadir pada bulan slip' },
  { name: 'HTE', hint: 'Jumlah hari tidak efektif (tidak hadir) pada bulan slip' },
  { name: 'mk', hint: 'Masa kerja (tahun)' },
  { name: 'bk', hint: 'Masa kerja (bulan)' },
  { name: 'tk', hint: 'Masa kerja (total)' },
  { name: 'Rk', hint: 'Grade / rank karyawan' },
  { name: 'OT1', hint: 'Jam lembur kategori 1' },
  { name: 'OT2', hint: 'Jam lembur kategori 2' },
  { name: 'OT3', hint: 'Jam lembur kategori 3' },
  { name: 'OT4', hint: 'Jam lembur kategori 4' },
  { name: 'OT5', hint: 'Jam lembur kategori 5' },
  { name: 'OTT', hint: 'Total jam lembur' },
  { name: 'UML', hint: 'Jumlah hari uang makan lembur (jam ≥ 20)' },
  { name: 'SPK', hint: 'Status pernikahan karyawan (konstanta teks)' },
  { name: 'KS', hint: 'Status karyawan (konstanta teks)' },
  { name: 'JBT', hint: 'Jabatan karyawan (konstanta teks)' },
]

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 2 })

/** Format nominal tampilan: `Rp 1.234.567`. Nilai kosong/NaN → em dash. Tidak pernah dicatat ke console. */
export function rupiah(n: number | string | null | undefined): string {
  if (n === null || n === undefined || n === '') return '—'
  const v = Number(n)
  return Number.isFinite(v) ? `Rp ${idr.format(v)}` : '—'
}

/** Parse input angka form; kosong/tidak valid/negatif → null. */
export function parseAmount(v: string | number | null | undefined): number | null {
  if (v === null || v === undefined || String(v).trim() === '') return null
  const n = Number(String(v).replace(',', '.'))
  return Number.isFinite(n) && n >= 0 ? n : null
}

export function currentYear(): number {
  return new Date().getFullYear()
}
