import { defineStore } from 'pinia'
import { computed, shallowRef } from 'vue'

import type { ActiveAnnouncement } from '@/modules/appadmin/types/announcement'
import { api, ApiError } from '@/shared/api/client'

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

  function drop(id: number): void {
    queue.value = queue.value.filter((a) => a.kind !== 'announcement' || a.id !== id)
  }

  /** Buang item sistem `password_expiry` dari antrean lokal (tanpa panggilan server). */
  function skipSystem(): void {
    queue.value = queue.value.filter((a) => a.kind !== 'password_expiry')
  }

  /**
   * Catat baca di server lalu maju ke item berikutnya.
   * 404 = pengumuman sudah tidak berlaku (dihapus/dinonaktifkan/lewat periode setelah modal dimuat)
   * → item dibuang dari antrean dan mengembalikan `'gone'`. Error lain dilempar (pemanggil menampilkan toast).
   */
  async function markRead(id: number): Promise<'read' | 'gone'> {
    try {
      await api.post(`/api/announcements/${id}/read`)
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) {
        drop(id)
        return 'gone'
      }
      throw e
    }
    drop(id)
    return 'read'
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

  return { queue, total, current, position, fetchActive, markRead, skipSystem, dismiss, reset }
})
