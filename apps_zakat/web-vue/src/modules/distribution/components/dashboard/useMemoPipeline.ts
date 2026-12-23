import { computed, onScopeDispose, reactive, shallowRef, watch } from 'vue'

import { api, type QueryParams } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { MemoPipelineResponse, MemoStage, MemoStageResponse, MemoTypeFilter, PipelineMode, StageSort } from './types'

export const PIPELINE_PATH = '/api/distribution/dashboard/memo-pipeline'

function todayIso(): string {
  const d = new Date()
  return [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-')
}

/** State filter + fetch kanban pipeline memo. */
export function useMemoPipeline() {
  const toast = useToast()
  const dateFrom = shallowRef(`${new Date().getFullYear()}-01-01`)
  const dateTo = shallowRef(todayIso())
  const memoType = shallowRef<MemoTypeFilter>('')
  const mode = shallowRef<PipelineMode>('open')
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
    data.value = null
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

  watch([dateFrom, dateTo, memoType, mode, agedOnly, overRealizedOnly], () => void load())
  watch(search, () => {
    invalidate()
    searchTimer = setTimeout(() => void load(), 400)
  })
  onScopeDispose(() => {
    latestRequest++
    clearTimeout(searchTimer)
  })

  return { dateFrom, dateTo, memoType, mode, search, agedOnly, overRealizedOnly, loading, error, data,
    appliedParams, sorts, stageLoading, stageErrors, load, sortStage }
}
