import { defineStore } from 'pinia'
import { shallowRef } from 'vue'

/**
 * State dialog Notifikasi Otorisasi (#20): `prompt` = tawaran setelah login,
 * `settings` = dibuka dari menu avatar. `eligible` diisi dari `/api/push/config`.
 */
export const usePushPromptStore = defineStore('push-prompt', () => {
  const open = shallowRef(false)
  const mode = shallowRef<'prompt' | 'settings'>('settings')
  const eligible = shallowRef(false)

  function show(next: 'prompt' | 'settings') {
    mode.value = next
    open.value = true
  }

  function reset() {
    open.value = false
    eligible.value = false
  }

  return { open, mode, eligible, show, reset }
})
