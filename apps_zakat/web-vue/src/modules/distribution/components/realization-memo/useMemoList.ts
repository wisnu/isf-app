import { computed, ref, shallowRef } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { MemoRow, PaginationState } from './types'

/** List state + loading (server-side pagination, filter tanggal + cari). */
export function useMemoList(apiPrefix: string) {
  const toast = useToast()

  const rows = ref<MemoRow[]>([])
  const loading = shallowRef(false)
  const errorMsg = shallowRef<string | null>(null)
  const hasLoaded = shallowRef(false)
  const page = shallowRef(1)
  const pageSize = shallowRef(25)
  const totalPages = shallowRef(1)
  const totalRec = shallowRef(0)

  // filters
  const filterSearch = ref('')
  const filterDateFrom = ref('')
  const filterDateTo = ref('')

  // show count
  const from = computed(() => rows.value.length === 0 ? 0 : (page.value - 1) * pageSize.value + 1)
  const to = computed(() => (page.value - 1) * pageSize.value + rows.value.length)

  async function load() {
    loading.value = true
    errorMsg.value = null
    try {
      const params: Record<string, string | number> = { page: page.value, page_size: pageSize.value }
      if (filterSearch.value.trim()) params.search = filterSearch.value.trim()
      if (filterDateFrom.value) params.date_from = filterDateFrom.value
      if (filterDateTo.value) params.date_to = filterDateTo.value

      const res = await api.get<{ rows: MemoRow[]; pagination: PaginationState }>(apiPrefix, params)
      rows.value = res.rows
      totalPages.value = res.pagination.total_pages
      totalRec.value = res.pagination.total
      pageSize.value = res.pagination.page_size
      hasLoaded.value = true
    } catch (e) {
      errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
      toast.error(errorMsg.value ?? 'Gagal memuat data')
    } finally {
      loading.value = false
    }
  }

  function goto(target: number) {
    page.value = Math.min(Math.max(1, target), totalPages.value || 1)
    load()
  }

  function search() {
    page.value = 1
    load()
  }

  return {
    rows, loading, errorMsg, hasLoaded, page, pageSize, totalPages, totalRec,
    filterSearch, filterDateFrom, filterDateTo, from, to, load, goto, search,
  }
}
