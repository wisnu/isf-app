import { shallowRef } from 'vue'

import { api } from '@/shared/api/client'
import { useFetch } from '@/shared/composables/useFetch'
import { useToast } from '@/shared/composables/useToast'

import type { MemoPipelineResponse, MemoTypeFilter } from './types'

function pad(n: number): string {
  return String(n).padStart(2, '0')
}

function todayIso(): string {
  const d = new Date()
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

/** State filter + fetch kanban pipeline memo. Loading/error/data independen dari KPI. */
export function useMemoPipeline() {
  const toast = useToast()

  const dateFrom = shallowRef(`${new Date().getFullYear()}-01-01`)
  const dateTo = shallowRef(todayIso())
  const memoType = shallowRef<MemoTypeFilter>('')

  const q = useFetch<MemoPipelineResponse>(() =>
    api.get<MemoPipelineResponse>('/api/distribution/dashboard/memo-pipeline', {
      date_from: dateFrom.value,
      date_to: dateTo.value,
      memo_type: memoType.value || undefined,
    }),
  )

  async function load() {
    if (!dateFrom.value || !dateTo.value) {
      toast.error('Tanggal awal dan akhir wajib diisi')
      return
    }
    if (dateFrom.value > dateTo.value) {
      toast.error('Tanggal awal tidak boleh melebihi tanggal akhir')
      return
    }
    await q.load()
    if (q.error.value) toast.error(q.error.value)
  }

  return { dateFrom, dateTo, memoType, loading: q.loading, error: q.error, data: q.data, load }
}
