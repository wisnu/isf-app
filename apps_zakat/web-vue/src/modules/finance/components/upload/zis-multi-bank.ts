/**
 * Upload ZIS Multi Bank — tipe + perhitungan bersama untuk halaman input
 * (UploadZisMultiBankView) dan renderer otorisasi (ZisMultiBankPayload).
 * Total dihitung dari kolom produk per baris (yang diposting dispatcher, H2).
 */

export type ZmbProductKey =
  | 'zakat_profesi'
  | 'zakat_maal'
  | 'zakat_fitrah'
  | 'zakat_perusahaan'
  | 'infaq'
  | 'infaq_terikat'
  | 'dpu'
  | 'anak_yatim'
  | 'anak_asuh'
  | 'titipan_wakaf'
  | 'titipan_qurban'
  | 'qurban'
  | 'non_halal'
  | 'fidyah'

export type ZmbRow = {
  row_no: number
  bank_account_no: string
  transaction_date: string
  description: string
  reference_no: string
  amount: number
  donor_id: number
  donor_name_from_desc: string
  is_donor_registered: string
  is_valid: boolean
  process_message: string
} & Record<ZmbProductKey, number>

export interface ZmbSummary {
  total_record: number
  total_valid: number
  total_invalid: number
  total_amount: number
}

export const ZMB_PRODUCTS: readonly { key: ZmbProductKey; label: string }[] = [
  { key: 'zakat_profesi', label: 'Zakat Profesi' },
  { key: 'zakat_maal', label: 'Zakat Maal' },
  { key: 'zakat_fitrah', label: 'Zakat Fitrah' },
  { key: 'zakat_perusahaan', label: 'Zakat Perusahaan' },
  { key: 'infaq', label: 'Infaq' },
  { key: 'infaq_terikat', label: 'Infaq Terikat' },
  { key: 'dpu', label: 'DPU' },
  { key: 'anak_yatim', label: 'Anak Yatim' },
  { key: 'anak_asuh', label: 'Anak Asuh' },
  { key: 'titipan_wakaf', label: 'Titipan Wakaf' },
  { key: 'titipan_qurban', label: 'Titipan Qurban' },
  { key: 'qurban', label: 'Qurban' },
  { key: 'non_halal', label: 'Non Halal' },
  { key: 'fidyah', label: 'Fidyah' },
]

export function zmbProduct(row: ZmbRow, key: ZmbProductKey): number {
  return Number(row[key]) || 0
}

export function zmbRowProductsTotal(row: ZmbRow): number {
  return ZMB_PRODUCTS.reduce((s, p) => s + zmbProduct(row, p.key), 0)
}

export function computeZmbSummary(rows: readonly ZmbRow[]): ZmbSummary {
  const valid = rows.filter((r) => r.is_valid).length
  return {
    total_record: rows.length,
    total_valid: valid,
    total_invalid: rows.length - valid,
    total_amount: rows.reduce((s, r) => s + zmbRowProductsTotal(r), 0),
  }
}
