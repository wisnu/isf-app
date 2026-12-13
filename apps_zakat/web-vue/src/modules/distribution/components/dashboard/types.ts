import type { MenuKey } from '@/shared/constants/menu-keys'

export type MemoStage = 'memo' | 'partial' | 'awaiting_lpj' | 'done'
export type MemoType = 'R' | 'N'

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
}

export interface MemoStageColumn {
  stage: MemoStage
  label: string
  count: number
  total_amount: number
  items: MemoCard[]
}

export interface MemoPipelineResponse {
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

/** Kolom yang menampilkan badge umur memo (> 90 hari). */
export const AGING_STAGES: readonly MemoStage[] = ['memo', 'partial']
export const AGING_THRESHOLD_DAYS = 90
