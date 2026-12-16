// Kontrak BFF /api/fundraising/dashboard/* (specs.md dashboard-penghimpunan).
// `api.get` sudah membuka envelope `{ data, meta }` — tipe di bawah adalah isi `data`.

export interface KpisData {
  month: number
  year: number
  branch: string | null
  realized: { amount: number; prev_amount: number; delta_pct: number | null }
  target: { available: boolean; year_target: number | null; ytd_realized: number; achievement_pct: number | null }
  transactions: { count: number; unique_donors: number; average_amount: number }
  new_donors: { count: number }
}

export interface TrendPoint {
  /** `YYYY-MM` */
  month: string
  realized: number
  target: number | null
}

export interface TrendData {
  branch: string | null
  target_available: boolean
  points: TrendPoint[]
}

export interface CompositionItem {
  fund_entity: number
  label: string
  amount: number
  share_pct: number
}

export interface CompositionData {
  month: number
  year: number
  branch: string | null
  total: number
  items: CompositionItem[]
}

export type DonorTrend = 'new' | 'up' | 'down' | 'same'

export interface TopDonorItem {
  rank: number
  donor_id: number
  donor_name: string
  /** `I` = individu, `C`/lainnya = korporat */
  donor_type: string
  amount: number
  transaction_count: number
  prev_amount: number
  trend: DonorTrend
}

export interface TopDonorsData {
  month: number
  year: number
  branch: string | null
  items: TopDonorItem[]
}

interface QueueSourceBase {
  link_menu_key: string
  error?: boolean
}

export interface QueueData {
  branch: string | null
  submissions: (QueueSourceBase & { pending: number; processing: number }) | null
  batches: (QueueSourceBase & { pending: number; processing: number; failed: number }) | null
  donation_confirm: (QueueSourceBase & { unconfirmed: number }) | null
}

export type HcMonthStatus = 'uploaded' | 'missing' | 'due' | 'upcoming'

export interface HcPrevDelta {
  employee_count: number | null
  /** null untuk user non all-branch */
  total_amount: number | null
}

export interface HcMonth {
  /** 'YYYY-MM' */
  period: string
  status: HcMonthStatus
  batch_id: number | null
  /** ISO YYYY-MM-DD */
  uploaded_at: string | null
  /** null untuk user non all-branch */
  uploaded_by: string | null
  transaction_date: string | null
  employee_count: number | null
  new_employee_count: number | null
  /** null untuk user non all-branch */
  total_amount: number | null
  prev_delta: HcPrevDelta | null
}

export interface HcSummary {
  last_period: string | null
  last_uploaded_at: string | null
  uploaded_count: number
  missing_periods: string[]
  /** status bulan berjalan; null bila tahun terpilih bukan tahun berjalan */
  current_status: HcMonthStatus | null
}

export interface HcStatusData {
  year: number
  months: HcMonth[]
  summary: HcSummary
}
