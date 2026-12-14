import { shallowRef } from 'vue'

import { ApiError } from '@/shared/api/client'

/**
 * Composable untuk fetch endpoint async dengan state loading/error/data.
 * Cocok untuk per-chart fetching di dashboard — tiap section punya state
 * sendiri, gagal di satu section tidak menggagalkan section lain.
 */
export function useFetch<T>(fetcher: () => Promise<T>) {
  const loading = shallowRef(false)
  const error = shallowRef<string | null>(null)
  const data = shallowRef<T | null>(null)
  /** Nomor request terakhir — respons dari request lama diabaikan (latest-wins). */
  let seq = 0

  async function load() {
    const id = ++seq
    loading.value = true
    error.value = null
    try {
      const result = (await fetcher()) as T
      if (id !== seq) return
      data.value = result
    } catch (e) {
      if (id !== seq) return
      if (e instanceof ApiError) {
        error.value = e.message || 'Gagal memuat data'
      } else {
        error.value = 'Gagal memuat data'
      }
      data.value = null
    } finally {
      if (id === seq) loading.value = false
    }
  }

  return { loading, error, data, load }
}
