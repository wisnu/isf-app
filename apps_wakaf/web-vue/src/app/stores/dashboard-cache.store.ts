import { defineStore } from 'pinia'
import { shallowRef } from 'vue'

interface CacheEntry<T> {
  data: T
  at: Date
}

const MAX_ENTRIES = 50

export const useDashboardCacheStore = defineStore('dashboard-cache', () => {
  const entries = new Map<string, CacheEntry<unknown>>()
  const generation = shallowRef(0)

  function get<T>(key: string): CacheEntry<T> | undefined {
    return entries.get(key) as CacheEntry<T> | undefined
  }

  function set<T>(key: string, data: T, at = new Date()) {
    entries.delete(key)
    entries.set(key, { data, at })
    if (entries.size > MAX_ENTRIES) {
      const oldest = entries.keys().next().value
      if (oldest !== undefined) entries.delete(oldest)
    }
  }

  function remove(key: string) {
    entries.delete(key)
  }

  function clear() {
    entries.clear()
    generation.value++
  }

  return { get, set, remove, clear, generation }
})
