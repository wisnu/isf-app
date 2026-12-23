import { computed, onScopeDispose, reactive, shallowRef, watch } from 'vue'

import { api, type QueryParams } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { MemoPipelineResponse, MemoStage, MemoStageResponse, MemoTypeFilter, PipelineMode, StageSort } from './types'

export const PIPELINE_PATH = '/api/distribution/dashboard/memo-pipeline'

function isoOf(d: Date): string {
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-')
}

function todayIso(): string {
  return isoOf(new Date())
}

/** Preset batas bawah memo belum selesai (mode open). */
export type OpenSincePreset = 'current_year' | 'last_12_months'

export function openSinceIso(preset: OpenSincePreset): string {
  const d = new Date()
  if (preset === 'current_year') return `${d.getFullYear()}-01-01`
  d.setFullYear(d.getFullYear() - 1)
  return isoOf(d)
}

/** State filter + fetch kanban pipeline memo. */
export function useMemoPipeline() {
  const toast = useToast()
  const dateFrom = shallowRef(`${new Date().getFullYear()}-01-01`)
  const dateTo = shallowRef(todayIso())
  const memoType = shallowRef<MemoTypeFilter>('')
  const mode = shallowRef<PipelineMode>('open')
  // Default 1 tahun terakhir: memo legacy (sejak 2013) tidak membanjiri kolom; bisa dimundurkan user.
  const openSince = shallowRef(openSinceIso('last_12_months'))
  const search = shallowRef('')
  const agedOnly = shallowRef(false)
  const overRealizedOnly = shallowRef(false)
  const loading = shallowRef(false)
  const error = shallowRef<string | null>(null)
  const data = shallowRef<MemoPipelineResponse | null>(null)
  const appliedParams = shallowRef<QueryParams>({})
  const sorts = reactive<Record<MemoStage, StageSort>>({
    memo: 'oldest', partial: 'oldest', awaiting_lpj: 'oldest', done: 'newest',
  })
  const stageLoading = reactive<Partial<Record<MemoStage, boolean>>>({})
  const stageErrors = reactive<Partial<Record<MemoStage, string>>>({})
  const stageRequests: Partial<Record<MemoStage, number>> = {}
  let latestRequest = 0
  let searchTimer: ReturnType<typeof setTimeout> | undefined

  const params = computed<QueryParams>(() => ({
    date_from: dateFrom.value,
    date_to: dateTo.value,
    memo_type: memoType.value || undefined,
    mode: mode.value,
    open_since: mode.value === 'open' ? openSince.value || undefined : undefined,
    search: search.value.trim() || undefined,
    aged_only: agedOnly.value,
    over_realized_only: overRealizedOnly.value,
  }))

  function invalidate() {
    latestRequest++
    clearTimeout(searchTimer)
    for (const stage of Object.keys(sorts) as MemoStage[]) {
      stageLoading[stage] = false
      delete stageErrors[stage]
    }
    // Data lama tetap tampil selama refresh (tanpa kedip skeleton); skeleton hanya saat belum ada data.
    error.value = null
    loading.value = true
  }

  async function load() {
    invalidate()
    const request = latestRequest
    const query = params.value
    try {
      if (!dateFrom.value || !dateTo.value) throw new Error('Tanggal awal dan akhir wajib diisi')
      if (dateFrom.value > dateTo.value) throw new Error('Tanggal awal tidak boleh melebihi tanggal akhir')
      const result = await api.get<MemoPipelineResponse>(PIPELINE_PATH, query)
      if (request !== latestRequest) return
      for (const col of result.stages) sorts[col.stage] = col.default_sort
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

  async function sortStage(stage: MemoStage, sort: StageSort) {
    if (!data.value) return
    const generation = latestRequest
    const request = (stageRequests[stage] ?? 0) + 1
    stageRequests[stage] = request
    const isCurrent = () => generation === latestRequest && request === stageRequests[stage]
    stageLoading[stage] = true
    delete stageErrors[stage]
    try {
      const result = await api.get<MemoStageResponse>(`${PIPELINE_PATH}/stage/${stage}`, {
        ...appliedParams.value, sort, page: 1, page_size: 50,
      })
      if (!isCurrent() || !data.value) return
      data.value = {
        ...data.value,
        stages: data.value.stages.map(col => col.stage === stage ? { ...col, items: result.rows } : col),
      }
      sorts[stage] = sort
    } catch (e) {
      if (!isCurrent()) return
      stageErrors[stage] = e instanceof Error ? e.message : 'Gagal mengurutkan memo'
      toast.error(stageErrors[stage]!)
    } finally {
      if (isCurrent()) stageLoading[stage] = false
    }
  }

  watch([dateFrom, dateTo, memoType, mode, openSince, agedOnly, overRealizedOnly], () => void load())
  watch(search, () => {
    invalidate()
    searchTimer = setTimeout(() => void load(), 400)
  })
  onScopeDispose(() => {
    latestRequest++
    clearTimeout(searchTimer)
  })

  return { dateFrom, dateTo, memoType, mode, openSince, search, agedOnly, overRealizedOnly, loading, error, data,
    appliedParams, sorts, stageLoading, stageErrors, load, sortStage }
}
