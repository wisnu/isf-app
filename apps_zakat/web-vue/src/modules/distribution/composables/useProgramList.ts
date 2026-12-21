import { onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { defaultPeriod } from '@/shared/utils/date'
import type { ProgramRow, Pagination } from '../components/program/types'

export function useProgramList(apiPrefix: string) {
  const toast = useToast()
  const rows        = ref<ProgramRow[]>([])
  const loading     = shallowRef(false)
  const errorMsg    = shallowRef<string | null>(null)
  const page        = shallowRef(1)
  const totalPages  = shallowRef(1)
  const totalRec    = shallowRef(0)
  const pageSize    = shallowRef(25)

  // filter
  const initialPeriod = defaultPeriod()
  const filterDateFrom  = ref(initialPeriod.date_from)
  const filterDateTo    = ref(initialPeriod.date_to)
  const filterProductId = ref('')
  const filterSearch    = ref('')

  // ── List ──────────────────────────────────────────────────────────────────────

  let requestId = 0
  let searchTimer: ReturnType<typeof setTimeout> | null = null

  async function loadData() {
    if (searchTimer) clearTimeout(searchTimer)
    searchTimer = null
    const currentRequest = ++requestId
    loading.value = true
    rows.value = []
    errorMsg.value = null
    try {
      const params = new URLSearchParams({ page: String(page.value), page_size: String(pageSize.value) })
      if (filterDateFrom.value) params.set('date_from', filterDateFrom.value)
      if (filterDateTo.value)   params.set('date_to',   filterDateTo.value)
      if (filterProductId.value) params.set('product_id', filterProductId.value)
      if (filterSearch.value.trim()) params.set('search', filterSearch.value.trim())

      const res = await api.get<{ rows: ProgramRow[]; pagination: Pagination }>(
        `${apiPrefix}?${params}`
      )
      if (currentRequest !== requestId) return
      rows.value       = res.rows
      totalPages.value = res.pagination.total_pages || 1
      totalRec.value   = res.pagination.total
    } catch (e) {
      if (currentRequest !== requestId) return
      errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
      totalRec.value = 0
      totalPages.value = 1
      page.value = 1
      toast.error(errorMsg.value)
    } finally {
      if (currentRequest === requestId) loading.value = false
    }
  }

  watch([filterDateFrom, filterDateTo, filterProductId, filterSearch], ([dateFrom, dateTo, productId], [previousFrom, previousTo, previousProductId]) => {
    page.value = 1
    if (searchTimer) clearTimeout(searchTimer)
    if (dateFrom !== previousFrom || dateTo !== previousTo || productId !== previousProductId) {
      loadData()
      return
    }
    // Invalidate the active request immediately, including during the search debounce.
    requestId++
    loading.value = true
    errorMsg.value = null
    rows.value = []
    searchTimer = setTimeout(loadData, 300)
  })

  onBeforeUnmount(() => {
    requestId++
    if (searchTimer) clearTimeout(searchTimer)
  })

  function prevPage() { if (page.value > 1) { page.value--; loadData() } }
  function nextPage() { if (page.value < totalPages.value) { page.value++; loadData() } }
  function changePageSize(s: number) { pageSize.value = s; page.value = 1; loadData() }

  function clearFilters() {
    const period = defaultPeriod()
    if (filterDateFrom.value === period.date_from && filterDateTo.value === period.date_to
      && !filterProductId.value && !filterSearch.value) {
      page.value = 1
      loadData()
      return
    }
    filterDateFrom.value  = period.date_from
    filterDateTo.value    = period.date_to
    filterProductId.value = ''
    filterSearch.value    = ''
  }

  return {
    rows, loading, errorMsg, page, totalPages, totalRec, pageSize,
    filterDateFrom, filterDateTo, filterProductId, filterSearch,
    loadData, prevPage, nextPage, changePageSize, clearFilters,
  }
}
