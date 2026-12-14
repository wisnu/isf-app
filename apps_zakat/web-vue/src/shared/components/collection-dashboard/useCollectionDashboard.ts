import { computed, shallowRef, watch } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { ApiError, api } from '@/shared/api/client'
import { useFetch } from '@/shared/composables/useFetch'
import { useToast } from '@/shared/composables/useToast'

import type { CompositionData, KpisData, QueueData, TopDonorsData, TrendData } from './types'

const BASE = '/api/fundraising/dashboard'

/**
 * State filter (bulan/tahun/cabang) + 5 fetch independen untuk dashboard penghimpunan.
 * Gagal satu widget tidak memengaruhi widget lain; ubah filter → semua widget reload.
 */
export function useCollectionDashboard() {
  const auth = useAuthStore()
  const toast = useToast()

  const now = new Date()
  const month = shallowRef(now.getMonth() + 1)
  const year = shallowRef(now.getFullYear())
  /** '' = semua cabang. Hanya dipakai bila branch_access === 'all'. */
  const branch = shallowRef('')

  const isAllBranch = computed(() => auth.user?.branch_access === 'all')

  function periodParams(): Record<string, string | undefined> {
    return {
      month: String(month.value),
      year: String(year.value),
      // Cabang efektif tetap diputuskan BFF; single-branch tidak mengirim pilihan apa pun.
      branch: isAllBranch.value && branch.value ? branch.value : undefined,
    }
  }

  const kpis = useFetch(() => api.get<KpisData>(`${BASE}/kpis`, periodParams()))
  const trend = useFetch(() => api.get<TrendData>(`${BASE}/trend`, periodParams()))
  const composition = useFetch(() => api.get<CompositionData>(`${BASE}/composition`, periodParams()))
  const topDonors = useFetch(() =>
    api.get<TopDonorsData>(`${BASE}/top-donors`, { ...periodParams(), limit: 10 }),
  )
  // Antrean = backlog saat ini: tanpa month/year; flag sumber ditentukan BFF.
  const queue = useFetch(() =>
    api.get<QueueData>(`${BASE}/queue`, { branch: periodParams().branch }),
  )

  /** top-donors 403 MENU_DENIED (D7) → widget disembunyikan, bukan error. */
  const topDonorsDenied = shallowRef(false)
  let topDonorsSeq = 0

  async function loadTopDonors() {
    const id = ++topDonorsSeq
    topDonorsDenied.value = false
    topDonors.data.value = null
    topDonors.loading.value = true
    topDonors.error.value = null
    try {
      const result = await api.get<TopDonorsData>(`${BASE}/top-donors`, {
        ...periodParams(),
        limit: 10,
      })
      if (id !== topDonorsSeq) return
      topDonors.data.value = result
    } catch (e) {
      if (id !== topDonorsSeq) return
      if (e instanceof ApiError && e.status === 403 && e.code === 'MENU_DENIED') {
        topDonorsDenied.value = true
      } else {
        topDonors.error.value = e instanceof ApiError ? e.message || 'Gagal memuat data' : 'Gagal memuat data'
      }
    } finally {
      if (id === topDonorsSeq) topDonors.loading.value = false
    }
  }

  const loaders = [
    { key: 'KPI', f: kpis },
    { key: 'tren', f: trend },
    { key: 'komposisi', f: composition },
    { key: 'antrean', f: queue },
  ]

  async function loadAll() {
    // Reset agar data periode lama tidak tampil basi saat loading.
    for (const { f } of loaders) f.data.value = null
    await Promise.all([...loaders.map(({ f }) => f.load()), loadTopDonors()])
    const failed = loaders.filter(({ f }) => f.error.value).map(({ key }) => key)
    if (topDonors.error.value) failed.push('top donatur')
    if (failed.length) {
      toast.error(`Gagal memuat: ${failed.join(', ')}`)
    }
  }

  async function reloadOne(f: { load: () => Promise<void>; data: { value: unknown } }) {
    f.data.value = null
    await f.load()
  }

  watch([month, year, branch], () => {
    void loadAll()
  })

  return {
    month,
    year,
    branch,
    isAllBranch,
    kpis,
    trend,
    composition,
    topDonors,
    topDonorsDenied,
    queue,
    loadAll,
    reloadOne,
    loadTopDonors,
  }
}
