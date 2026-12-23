import type { MenuKey } from '@/shared/constants/menu-keys'

export type MemoStage = 'memo' | 'partial' | 'awaiting_lpj' | 'done'
export type MemoType = 'R' | 'N'
export type PipelineMode = 'open' | 'range'
export type StageSort = 'oldest' | 'newest' | 'amount'

export const STAGE_SORT_OPTIONS: { value: StageSort; label: string }[] = [
  { value: 'oldest', label: 'Terlama' },
  { value: 'newest', label: 'Terbaru' },
  { value: 'amount', label: 'Nominal terbesar' },
]

export interface MemoPipelineSummary {
  open_count: number
  open_remaining_amount: number
  aged_count: number
  awaiting_lpj_count: number
  over_realized_count: number
}

export interface MemoStageResponse {
  rows: MemoCard[]
  pagination: { page: number; page_size: number; total: number; total_pages: number }
}

export interface MemoCard {
  memo_id: number
  memo_number: string
  memo_subject: string | null
  memo_date: string
  memo_type: MemoType
  branch_code: string | null
  memo_amount: number
  realized_amount: number
  realization_count: number
  age_days: number
  has_return: boolean
  remaining_amount: number
  realized_pct: number
  over_realized: boolean
  lpj_pending_days: number | null
}

export interface MemoStageColumn {
  stage: MemoStage
  label: string
  count: number
  total_amount: number
  remaining_amount: number
  aged_count: number
  default_sort: StageSort
  items: MemoCard[]
}

export interface MemoPipelineResponse {
  mode: PipelineMode
  /** Batas bawah tanggal memo tahap belum selesai (mode open); null = tanpa batas. */
  open_since: string | null
  summary: MemoPipelineSummary
  date_from: string
  date_to: string
  item_limit: number
  stages: MemoStageColumn[]
}

/** Filter jenis memo: '' = semua. */
export type MemoTypeFilter = '' | MemoType

// Konstanta bertipe MenuKey — typo gagal di vue-tsc.
export const MEMO_REGULAR_KEY: MenuKey = 'distribution.program.memo-regular'
export const MEMO_NON_REGULAR_KEY: MenuKey = 'distribution.program.memo-non-regular'

/** Kolom yang menampilkan badge umur memo. */
export const AGING_STAGES: readonly MemoStage[] = ['memo', 'partial']
export const AGING_THRESHOLD_DAYS = 90
export const AGING_LOW_DAYS = 30
export const AGING_MEDIUM_DAYS = 60

export function agingTier(card: Pick<MemoCard, 'age_days'>): 30 | 60 | 90 | null {
  if (card.age_days > AGING_THRESHOLD_DAYS) return AGING_THRESHOLD_DAYS
  if (card.age_days > AGING_MEDIUM_DAYS) return AGING_MEDIUM_DAYS
  if (card.age_days > AGING_LOW_DAYS) return AGING_LOW_DAYS
  return null
}

/** Detail satu memo (GET /api/distribution/dashboard/memo-pipeline/{memo_id}). */
export interface MemoDetailLine {
  memo_detail_id: number
  mustahiq_name: string | null
  product_name: string | null
  program_detail_name: string | null
  amount: number
}

export interface MemoRealization {
  realization_id: number
  realization_date: string | null
  realization_description: string | null
  realization_location: string | null
  realization_amount: number
  /** 'Y' = uang muka / piutang. */
  status_receivables: string | null
  /** 'Y' = LPJ sudah diterima. */
  status_reclpj: string | null
  return_amount: number
  return_count: number
}

export interface MemoPipelineDetail {
  memo_id: number
  memo_number: string | null
  memo_subject: string | null
  memo_date: string | null
  memo_type: MemoType | null
  memo_from: string | null
  memo_to: string | null
  branch_code: string | null
  user_input: string | null
  memo_amount: number
  realized_amount: number
  return_amount: number
  age_days: number
  stage: MemoStage
  stage_label: string
  details: MemoDetailLine[]
  realizations: MemoRealization[]
}

/** Kelas badge per tahap (dipakai di modal detail). */
export const STAGE_BADGE_CLASS: Record<MemoStage, string> = {
  memo: 'bg-surface-muted text-secondary',
  partial: 'bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300',
  awaiting_lpj: 'bg-amber-100 text-amber-700 dark:bg-amber-500/20 dark:text-amber-300',
  done: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300',
}
