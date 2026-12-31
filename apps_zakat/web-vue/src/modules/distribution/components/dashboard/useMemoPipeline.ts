import { computed, onScopeDispose, shallowRef, watch } from 'vue'

import { api, type QueryParams } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { MemoPipelineResponse, MemoTypeFilter } from './types'

export const PIPELINE_PATH = '/api/distribution/dashboard/memo-pipeline'

/** Preset periode tanggal memo — satu filter untuk semua kolom. */
export type PipelinePeriod = 'last_12_months' | 'current_year' | 'last_year' | 'all'

export const PERIOD_OPTIONS: { value: PipelinePeriod; label: string }[] = [
  { value: 'last_12_months', label: '1 tahun terakhir' },
  { value: 'current_year', label: 'Tahun berjalan' },
  { value: 'last_year', label: 'Tahun lalu' },
  { value: 'all', label: 'Semua tahun' },
]

function isoOf(d: Date): string {
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-')
}

function yearAgoIso(today: Date): string {
  const d = new Date(today)
  d.setFullYear(d.getFullYear() - 1)
  return isoOf(d)
}

/**
 * Preset → parameter API.
 * - Periode berbatas: mode `range` (semua kolom dibatasi tanggal memo).
 * - "Semua tahun": mode `open` tanpa `open_since` (memo belum selesai sejak awal data);
 *   kolom Selesai tetap 1 tahun terakhir karena API membatasi rentang 366 hari.
 */
export function periodParams(period: PipelinePeriod, today = new Date()): QueryParams {
  const y = today.getFullYear()
  const todayIso = isoOf(today)
  switch (period) {
    case 'current_year':
      return { mode: 'range', date_from: `${y}-01-01`, date_to: todayIso }
    case 'last_year':
      return { mode: 'range', date_from: `${y - 1}-01-01`, date_to: `${y - 1}-12-31` }
    case 'all':
      return { mode: 'open', date_from: yearAgoIso(today), date_to: todayIso }
    default:
      return { mode: 'range', date_from: yearAgoIso(today), date_to: todayIso }
  }
}

/** State filter + fetch kanban pipeline memo. */
export function useMemoPipeline() {
  const toast = useToast()
  const period = shallowRef<PipelinePeriod>('last_12_months')
  const memoType = shallowRef<MemoTypeFilter>('')
  const agedOnly = shallowRef(false)
  const overRealizedOnly = shallowRef(false)
  const loading = shallowRef(false)
  const error = shallowRef<string | null>(null)
  const data = shallowRef<MemoPipelineResponse | null>(null)
  const appliedParams = shallowRef<QueryParams>({})
  let latestRequest = 0

  const params = computed<QueryParams>(() => ({
    ...periodParams(period.value),
    memo_type: memoType.value || undefined,
    aged_only: agedOnly.value,
    over_realized_only: overRealizedOnly.value,
  }))

  async function load() {
    const request = ++latestRequest
    const query = params.value
    // Data lama tetap tampil selama refresh (tanpa kedip skeleton); skeleton hanya saat belum ada data.
    error.value = null
    loading.value = true
    try {
      const result = await api.get<MemoPipelineResponse>(PIPELINE_PATH, query)
      if (request !== latestRequest) return
      appliedParams.value = query
      data.value = result
    } catch (e) {
      if (request !== latestRequest) return
      error.value = e instanceof Error ? e.message : 'Gagal memuat pipeline memo'
      toast.error(error.value)
    } finally {
      if (request === latestRequest) loading.value = false
    }
  }

  watch([period, memoType, agedOnly, overRealizedOnly], () => void load())
  onScopeDispose(() => {
    latestRequest++
  })

  return { period, memoType, agedOnly, overRealizedOnly, loading, error, data, appliedParams, load }
}
