import { onBeforeUnmount, ref, shallowRef, watch } from 'vue'

import { api, ApiError, type QueryParams } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

interface Pagination {
  page: number
  page_size: number
  total: number
  total_pages: number
}

interface ListResponse<T> {
  rows: T[]
  pagination: Pagination
}

/**
 * State daftar berhalaman untuk halaman master HR: pagination di ATAS tabel (default 25),
 * pencarian ber-debounce, dan feedback error via toast. Data dimuat lewat `load()`.
 */
export function usePagedList<T>(path: string, extraParams: () => QueryParams = () => ({}), errorLabel = 'data') {
  const toast = useToast()
  const rows = ref<T[]>([]) as { value: T[] }
  const loading = shallowRef(false)
  const page = shallowRef(1)
  const pageSize = shallowRef(25)
  const total = shallowRef(0)
  const totalPages = shallowRef(1)
  const search = shallowRef('')

  async function load() {
    loading.value = true
    try {
      const res = await api.get<ListResponse<T>>(path, {
        page: page.value,
        page_size: pageSize.value,
        search: search.value.trim() || undefined,
        ...extraParams(),
      })
      rows.value = res.rows
      total.value = res.pagination.total
      totalPages.value = Math.max(1, res.pagination.total_pages)
    } catch (e) {
      rows.value = []
      toast.error(e instanceof ApiError ? e.message : `Gagal memuat ${errorLabel}`)
    } finally {
      loading.value = false
    }
  }

  let timer: ReturnType<typeof setTimeout> | null = null
  watch(search, () => {
    if (timer) clearTimeout(timer)
    timer = setTimeout(() => {
      page.value = 1
      void load()
    }, 300)
  })
  onBeforeUnmount(() => {
    if (timer) clearTimeout(timer)
  })

  function prev() {
    if (page.value > 1) {
      page.value--
      void load()
    }
  }
  function next() {
    if (page.value < totalPages.value) {
      page.value++
      void load()
    }
  }
  function changePageSize(size: number) {
    pageSize.value = size
    page.value = 1
    void load()
  }
  function reset() {
    page.value = 1
    void load()
  }

  return { rows, loading, page, pageSize, total, totalPages, search, load, prev, next, changePageSize, reset }
}
