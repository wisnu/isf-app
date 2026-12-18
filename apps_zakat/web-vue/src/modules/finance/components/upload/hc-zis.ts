/**
 * Upload ZIS Rutin (HC) — tipe + perhitungan bersama untuk halaman input
 * (UploadZisRoutineView) dan renderer otorisasi (HcZisPayload). Total selalu dihitung
 * dari baris item, bukan dari `totals` yang dikirim klien.
 */

export interface HCZisItem {
  data_no: number
  employee_number: string
  employee_name: string
  business_area_code: string
  business_area_desc: string
  birth_place: string
  work_area_name: string
  mobile_phone: string
  birth_date: string
  gender: string
  marital_status: string
  position: string
  organization_unit: string
  zakat_amount: number
  infaq_amount: number
  anak_asuh_amount: number
  anak_yatim_amount: number
  wakaf_amount: number
  taqurma_amount: number
  total_amount: number
}

export interface HCZisTotals {
  zakat_amount: number
  zakat_count: number
  infaq_amount: number
  infaq_count: number
  anak_asuh_amount: number
  anak_asuh_count: number
  anak_yatim_amount: number
  anak_yatim_count: number
  wakaf_amount: number
  wakaf_count: number
  taqurma_amount: number
  taqurma_count: number
  grand_total: number
  grand_count: number
}

export type HcFundKey = 'zakat' | 'infaq' | 'anak_asuh' | 'anak_yatim' | 'wakaf' | 'taqurma'

export const HC_FUNDS: readonly { key: HcFundKey; label: string; short: string }[] = [
  { key: 'zakat', label: 'Zakat', short: 'Zakat' },
  { key: 'infaq', label: 'Infaq / Shodaqoh', short: 'Infaq/Shodaqoh' },
  { key: 'anak_asuh', label: 'Anak Asuh', short: 'Anak Asuh' },
  { key: 'anak_yatim', label: 'Anak Yatim', short: 'Anak Yatim' },
  { key: 'wakaf', label: 'Wakaf', short: 'Wakaf' },
  { key: 'taqurma', label: 'Taqurma', short: 'Taqurma' },
]

export function hcAmount(item: HCZisItem, key: HcFundKey): number {
  return Number(item[`${key}_amount`]) || 0
}

export function hcRowTotal(item: HCZisItem): number {
  return HC_FUNDS.reduce((s, f) => s + hcAmount(item, f.key), 0)
}

/** Dana yang diposting dispatcher (wakaf / fund_entity 3 dilewati). */
const POSTED_FUNDS = HC_FUNDS.filter((f) => f.key !== 'wakaf')

/**
 * Cermin dispatcher `hc_zis/commit.py`: per dana hanya nominal > 0 yang diposting (koreksi
 * negatif tidak diposting); baris dilewati bila tidak ada satu pun dana non-wakaf > 0.
 */
export function hcIsPosted(item: HCZisItem): boolean {
  return POSTED_FUNDS.some((f) => hcAmount(item, f.key) > 0)
}

export function hcPostedAmount(item: HCZisItem): number {
  if (!hcIsPosted(item)) return 0
  return POSTED_FUNDS.reduce((s, f) => s + Math.max(0, hcAmount(item, f.key)), 0)
}

export function hcPostedSummary(items: readonly HCZisItem[]): { count: number; amount: number } {
  let count = 0
  let amount = 0
  for (const item of items) {
    if (hcIsPosted(item)) {
      count += 1
      amount += hcPostedAmount(item)
    }
  }
  return { count, amount }
}

export function computeHcTotals(items: readonly HCZisItem[]): HCZisTotals {
  const t: HCZisTotals = {
    zakat_amount: 0, zakat_count: 0, infaq_amount: 0, infaq_count: 0,
    anak_asuh_amount: 0, anak_asuh_count: 0, anak_yatim_amount: 0, anak_yatim_count: 0,
    wakaf_amount: 0, wakaf_count: 0, taqurma_amount: 0, taqurma_count: 0,
    grand_total: 0, grand_count: items.length,
  }
  for (const item of items) {
    for (const f of HC_FUNDS) {
      const v = hcAmount(item, f.key)
      // Hanya nominal > 0 (sama dengan backend `compute_totals`): koreksi negatif tidak diposting.
      if (v > 0) {
        t[`${f.key}_amount`] += v
        t[`${f.key}_count`] += 1
      }
    }
  }
  t.grand_total = HC_FUNDS.reduce((s, f) => s + t[`${f.key}_amount`], 0)
  return t
}
