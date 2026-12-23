import { defineStore } from 'pinia'
import { computed, shallowRef } from 'vue'

import type { ActiveAnnouncement } from '@/modules/appadmin/types/announcement'
import { api } from '@/shared/api/client'

/**
 * Antrean pengumuman post-login. Server sudah mengurutkan (critical → warning → info).
 * `fetchActive()` dipicu sekali per login oleh App.vue (setelah dialog passkey/push selesai).
 */
export const useAnnouncementStore = defineStore('announcement', () => {
  const queue = shallowRef<ActiveAnnouncement[]>([])
  const total = shallowRef(0)
  let seq = 0

  const current = computed(() => queue.value[0] ?? null)
  const position = computed(() => (current.value ? total.value - queue.value.length + 1 : 0))

  async function fetchActive(): Promise<void> {
    const mine = ++seq
    try {
      const rows = await api.get<ActiveAnnouncement[]>('/api/announcements/active')
      if (mine !== seq) return
      queue.value = rows
      total.value = rows.length
    } catch {
      // Pengecualian sadar aturan #9: fetch latar saat login — kegagalan tidak boleh
      // memblokir aplikasi atau memunculkan toast; pengumuman muncul lagi di login berikutnya.
    }
  }

  /** Catat baca di server lalu maju ke item berikutnya. Melempar bila gagal (pemanggil menampilkan toast). */
  async function markRead(id: number): Promise<void> {
    await api.post(`/api/announcements/${id}/read`)
    queue.value = queue.value.filter((a) => a.id !== id)
  }

  /** Tutup tanpa "Mengerti": tidak dicatat baca; muncul lagi di login berikutnya. */
  function dismiss(): void {
    queue.value = []
  }

  function reset(): void {
    seq++
    queue.value = []
    total.value = 0
  }

  return { queue, total, current, position, fetchActive, markRead, dismiss, reset }
})
