import { computed, ref, shallowRef } from 'vue'
import { acceptHMRUpdate, defineStore } from 'pinia'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { isActiveJob, type CreateExportBody, type ExportConfig, type ExportJob } from '@/types/export-job'

const POLL_MS = 4000
const DEFAULT_CONFIG: ExportConfig = { retention_hours: 24, max_active_per_user: 2 }

// Export di belakang layar (#52 Fase 2). Job milik user; polling hanya saat ada job aktif.
export const useExportsStore = defineStore('exports', () => {
  const toast = useToast()
  const jobs = ref<ExportJob[]>([])
  const config = shallowRef<ExportConfig>({ ...DEFAULT_CONFIG })
  const loaded = shallowRef(false)
  const loading = shallowRef(false)
  const busyIds = ref<string[]>([])
  // Hanya di memori: job DONE yang sudah diunduh di sesi ini (tidak menyimpan apa pun di storage).
  const downloadedIds = ref<string[]>([])

  let timer: ReturnType<typeof setTimeout> | null = null
  let started = false
  let inflight = false

  const activeCount = computed(() => jobs.value.filter(isActiveJob).length)
  // Badge: job aktif + job siap yang belum diunduh.
  const badgeCount = computed(
    () => activeCount.value + jobs.value.filter((j) => j.status === 'DONE' && !downloadedIds.value.includes(j.id)).length,
  )

  function setBusy(id: string, on: boolean) {
    busyIds.value = on ? [...busyIds.value, id] : busyIds.value.filter((x) => x !== id)
  }

  function schedule() {
    if (timer) clearTimeout(timer)
    timer = null
    if (!started || !activeCount.value) return
    timer = setTimeout(() => void refresh(), POLL_MS)
  }

  function notifyTransitions(prev: ExportJob[], next: ExportJob[]) {
    const before = new Map(prev.map((j) => [j.id, j.status]))
    for (const j of next) {
      const was = before.get(j.id)
      if (!was || !(was === 'QUEUED' || was === 'RUNNING')) continue
      if (j.status === 'DONE') {
        toast.success(`Export siap: ${j.title}`, 10000, { label: 'Unduh', onClick: () => void download(j) })
      } else if (j.status === 'FAILED') {
        toast.error(`Export gagal: ${j.title}${j.error ? ` — ${j.error}` : ''}`, 10000)
      }
    }
  }

  async function refresh(silent = true) {
    if (inflight) return
    inflight = true
    if (!silent) loading.value = true
    try {
      const next = await api.get<ExportJob[]>('/api/exports')
      if (loaded.value) notifyTransitions(jobs.value, next)
      jobs.value = next
      loaded.value = true
    } catch (e) {
      if (!silent) toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar export')
    } finally {
      inflight = false
      loading.value = false
      schedule()
    }
  }

  async function loadConfig() {
    try {
      config.value = await api.get<ExportConfig>('/api/exports/config')
    } catch {
      // pakai default; teks tetap benar untuk konfigurasi bawaan
    }
  }

  function onFocus() {
    if (started) void refresh()
  }

  function start() {
    if (started) return
    started = true
    window.addEventListener('focus', onFocus)
    void loadConfig()
    void refresh()
  }

  function stop() {
    started = false
    if (timer) clearTimeout(timer)
    timer = null
    window.removeEventListener('focus', onFocus)
    jobs.value = []
    downloadedIds.value = []
    loaded.value = false
    config.value = { ...DEFAULT_CONFIG }
  }

  /** Buat job. Lempar ulang ApiError agar pemanggil bisa memberi pesan spesifik (mis. 429). */
  async function create(body: CreateExportBody): Promise<ExportJob> {
    const job = await api.post<ExportJob>('/api/exports', body)
    jobs.value = [job, ...jobs.value.filter((j) => j.id !== job.id)]
    loaded.value = true
    schedule()
    return job
  }

  async function remove(job: ExportJob) {
    setBusy(job.id, true)
    try {
      await api.delete<void>(`/api/exports/${job.id}`)
      jobs.value = jobs.value.filter((j) => j.id !== job.id)
      toast.success('Export dihapus')
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : 'Gagal menghapus export')
    } finally {
      setBusy(job.id, false)
      schedule()
    }
  }

  async function download(job: ExportJob) {
    setBusy(job.id, true)
    try {
      await api.downloadBlob(`/api/exports/${job.id}/download`, job.file_name ?? `export-${job.id}.${job.format}`)
      if (!downloadedIds.value.includes(job.id)) downloadedIds.value = [...downloadedIds.value, job.id]
      toast.success('File diunduh')
    } catch (e) {
      if (e instanceof ApiError && e.status === 410) {
        toast.error('File sudah kedaluwarsa')
        void refresh()
      } else {
        toast.error(e instanceof ApiError ? `Gagal mengunduh: ${e.message}` : 'Gagal mengunduh file')
      }
    } finally {
      setBusy(job.id, false)
    }
  }

  // Mulai/berhenti mengikuti sesi login (dipanggil dari AppHeader, yang hanya tampil saat login).
  function sync() {
    if (useAuthStore().user) start()
    else stop()
  }

  return { jobs, config, loaded, loading, busyIds, downloadedIds, activeCount, badgeCount, refresh, create, remove, download, start, stop, sync }
})

if (import.meta.hot) {
  import.meta.hot.accept(acceptHMRUpdate(useExportsStore, import.meta.hot))
}
