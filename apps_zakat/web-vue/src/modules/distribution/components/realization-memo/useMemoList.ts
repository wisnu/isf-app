import { computed, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { defaultPeriod } from '@/shared/utils/date'

import type { MemoRow, PaginationState } from './types'

/** List state + loading (server-side pagination, filter tanggal + cari). */
export function useMemoList(apiPrefix: string) {
  const toast = useToast()

  const rows = ref<MemoRow[]>([])
  const loading = shallowRef(false)
  const errorMsg = shallowRef<string | null>(null)
  const page = shallowRef(1)
  const pageSize = shallowRef(25)
  const totalPages = shallowRef(1)
  const totalRec = shallowRef(0)

  // filters
  const filterSearch = ref('')
  const period = defaultPeriod()
  const filterDateFrom = ref(period.date_from)
  const filterDateTo = ref(period.date_to)

  let latestRequest = 0

  // show count
  const from = computed(() => rows.value.length === 0 ? 0 : (page.value - 1) * pageSize.value + 1)
  const to = computed(() => rows.value.length === 0 ? 0 : (page.value - 1) * pageSize.value + rows.value.length)

  async function load(targetPage = page.value, targetSize = pageSize.value) {
    const requestId = ++latestRequest
    if (filterDateFrom.value && filterDateTo.value && filterDateFrom.value > filterDateTo.value) {
      errorMsg.value = 'Tanggal Dari tidak boleh melebihi tanggal Sampai.'
      loading.value = false
      toast.error(errorMsg.value)
      return
    }

    loading.value = true
    errorMsg.value = null
    try {
      const params: Record<string, string | number> = { page: targetPage, page_size: targetSize }
      if (filterSearch.value.trim()) params.search = filterSearch.value.trim()
      if (filterDateFrom.value) params.date_from = filterDateFrom.value
      if (filterDateTo.value) params.date_to = filterDateTo.value

      const res = await api.get<{ rows: MemoRow[]; pagination: PaginationState }>(apiPrefix, params)
      if (requestId !== latestRequest) return

      rows.value = res.rows
      page.value = res.pagination.page
      totalPages.value = Math.max(1, res.pagination.total_pages)
      totalRec.value = res.pagination.total
      pageSize.value = res.pagination.page_size
      toast.success('Data berhasil dimuat.')
    } catch (e) {
      if (requestId !== latestRequest) return
      errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
      toast.error(errorMsg.value ?? 'Gagal memuat data')
    } finally {
      if (requestId === latestRequest) loading.value = false
    }
  }

  function goto(target: number) {
    load(Math.min(Math.max(1, target), totalPages.value))
  }

  function search() {
    load(1)
  }

  function changePageSize(size: number) {
    load(1, size)
  }

  return {
    rows, loading, errorMsg, page, pageSize, totalPages, totalRec,
    filterSearch, filterDateFrom, filterDateTo, from, to, load, goto, search, changePageSize,
  }
}
