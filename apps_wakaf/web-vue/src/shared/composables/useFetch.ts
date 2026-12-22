import { ref, shallowRef, watch } from 'vue'

import { useDashboardCacheStore } from '@/app/stores/dashboard-cache.store'

import { ApiError } from '@/shared/api/client'

/**
 * Composable untuk fetch endpoint async dengan state loading/error/data.
 * Cocok untuk per-chart fetching di dashboard — tiap section punya state
 * sendiri, gagal di satu section tidak menggagalkan section lain.
 */
export function useFetch<T>(fetcher: () => Promise<T>, opts?: { cacheKey?: () => string }) {
  const loading = shallowRef(false)
  const error = shallowRef<string | null>(null)
  const data = opts?.cacheKey ? shallowRef<T | null>(null) : ref<T | null>(null)
  const updatedAt = shallowRef<Date | null>(null)
  const refreshing = shallowRef(false)
  const cacheKey = opts?.cacheKey
  const cache = cacheKey ? useDashboardCacheStore() : undefined
  /** Nomor request terakhir — respons dari request lama diabaikan (latest-wins). */
  let seq = 0

  // Invalidate pending responses and visible cached data when the session changes.
  if (cache) {
    watch(() => cache.generation, () => {
      seq++
      data.value = null
      updatedAt.value = null
      loading.value = false
      refreshing.value = false
      error.value = null
    }, { flush: 'sync' })
  }

  async function load() {
    const id = ++seq
    const key = cacheKey?.()
    const generation = cache?.generation
    const entry = key !== undefined ? cache?.get<T>(key) : undefined
    if (cache) {
      data.value = entry?.data ?? null
      updatedAt.value = entry?.at ?? null
    }
    loading.value = !entry
    refreshing.value = !!entry
    error.value = null
    try {
      const result = (await fetcher()) as T
      if (id !== seq || generation !== cache?.generation) return
      data.value = result
      updatedAt.value = new Date()
      if (key !== undefined) cache?.set(key, result, updatedAt.value)
    } catch (e) {
      if (id !== seq || generation !== cache?.generation) return
      if (e instanceof ApiError) {
        error.value = e.message || 'Gagal memuat data'
      } else {
        error.value = 'Gagal memuat data'
      }
      data.value = null
      updatedAt.value = null
      if (key !== undefined) cache?.remove(key)
    } finally {
      if (id === seq) {
        loading.value = false
        refreshing.value = false
      }
    }
  }

  return { loading, error, data, load, updatedAt, refreshing }
}
