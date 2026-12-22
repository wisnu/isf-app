import { onScopeDispose, readonly, ref } from 'vue'

/** Status koneksi browser (navigator.onLine + event online/offline). */
export function useOnline() {
  const isOnline = ref(typeof navigator === 'undefined' ? true : navigator.onLine)
  const setOnline = () => { isOnline.value = true }
  const setOffline = () => { isOnline.value = false }

  window.addEventListener('online', setOnline)
  window.addEventListener('offline', setOffline)
  onScopeDispose(() => {
    window.removeEventListener('online', setOnline)
    window.removeEventListener('offline', setOffline)
  })

  return { isOnline: readonly(isOnline) }
}
