/**
 * Upload ZIS Non Rutin — tipe + perhitungan bersama untuk halaman input
 * (UploadZisNonRoutineView) dan renderer otorisasi (ZisNonRoutinePayload).
 * Semua angka dihitung dari baris, bukan dari ringkasan respons.
 */

export interface ZnrRow {
  row_no: number
  bank_account_no?: string
  transaction_date: string
  description: string
  amount: number
  donor_id: number
  donor_name_from_desc: string
  is_donor_registered: string
  is_valid: boolean
  process_message: string
}

export interface ZnrSummary {
  total_record: number
  total_valid: number
  total_invalid: number
  total_amount: number
}

export function znrAmount(row: ZnrRow): number {
  return Number(row.amount) || 0
}

export function computeZnrSummary(rows: readonly ZnrRow[]): ZnrSummary {
  const valid = rows.filter((r) => r.is_valid).length
  return {
    total_record: rows.length,
    total_valid: valid,
    total_invalid: rows.length - valid,
    total_amount: rows.reduce((s, r) => s + znrAmount(r), 0),
  }
}

export type ZnrDonorKind = 'registered' | 'new' | 'default'

export function znrDonorKind(row: ZnrRow): ZnrDonorKind {
  if (row.is_donor_registered === 'T') return 'registered'
  return row.donor_name_from_desc ? 'new' : 'default'
}
