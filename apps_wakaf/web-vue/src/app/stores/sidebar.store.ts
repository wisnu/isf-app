import { shallowRef } from 'vue'
import { acceptHMRUpdate, defineStore } from 'pinia'

const STORAGE_KEY = 'isf-sidebar-collapsed'

export const useSidebarStore = defineStore('sidebar', () => {
  // collapsed: hanya dipakai di desktop (persist). mobileOpen: drawer HP (tidak persist).
  const collapsed = shallowRef(false)
  const mobileOpen = shallowRef(false)

  function init() {
    collapsed.value = localStorage.getItem(STORAGE_KEY) === '1'
  }

  function toggle() {
    collapsed.value = !collapsed.value
    localStorage.setItem(STORAGE_KEY, collapsed.value ? '1' : '0')
  }

  function openMobile() {
    mobileOpen.value = true
  }

  function closeMobile() {
    mobileOpen.value = false
  }

  return { collapsed, mobileOpen, init, toggle, openMobile, closeMobile }
})

if (import.meta.hot) {
  import.meta.hot.accept(acceptHMRUpdate(useSidebarStore, import.meta.hot))
}
