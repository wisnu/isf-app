import { shallowRef } from 'vue'
import { acceptHMRUpdate, defineStore } from 'pinia'

const STORAGE_KEY = 'isf-sidebar-favorites'

/**
 * Menu favorit user (path route), disimpan di localStorage. Dipakai bersama oleh
 * sidebar (tab ⭐ Favorit) dan dashboard modul (Akses Favorit) agar selalu sinkron.
 */
export const useFavoritesStore = defineStore('favorites', () => {
  const items = shallowRef<Set<string>>(new Set())

  function init() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY)
      if (raw) items.value = new Set(JSON.parse(raw) as string[])
    } catch { /* abaikan data rusak */ }
  }

  function has(to: string): boolean {
    return items.value.has(to)
  }

  function toggle(to: string) {
    const next = new Set(items.value)
    if (next.has(to)) next.delete(to)
    else next.add(to)
    items.value = next
    localStorage.setItem(STORAGE_KEY, JSON.stringify([...next]))
  }

  init()

  return { items, has, toggle }
})

if (import.meta.hot) {
  import.meta.hot.accept(acceptHMRUpdate(useFavoritesStore, import.meta.hot))
}
