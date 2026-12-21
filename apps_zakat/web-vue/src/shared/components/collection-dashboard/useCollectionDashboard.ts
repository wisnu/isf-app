import { computed, shallowRef, watch, type InjectionKey } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { ApiError, api } from '@/shared/api/client'
import { useDashboardFreshness } from '@/shared/composables/useDashboardFreshness'
import { useFetch } from '@/shared/composables/useFetch'
import { useToast } from '@/shared/composables/useToast'

import type {
  CompositionData,
  HcStatusData,
  KpisData,
  QueueData,
  TopDonorsData,
  TrendData,
} from './types'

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

  function periodUrl(widget: string) {
    const params = periodParams()
    const query = new URLSearchParams({ month: String(month.value), year: String(year.value) })
    if (params.branch) query.set('branch', params.branch)
    return `${BASE}/${widget}?${query}`
  }

  const kpisUrl = () => periodUrl('kpis')
  const trendUrl = () => periodUrl('trend')
  const compositionUrl = () => periodUrl('composition')
  const kpis = useFetch(() => api.get<KpisData>(kpisUrl()), { cacheKey: kpisUrl })
  const trend = useFetch(() => api.get<TrendData>(trendUrl()), { cacheKey: trendUrl })
  const composition = useFetch(() => api.get<CompositionData>(compositionUrl()), { cacheKey: compositionUrl })
  const topDonors = useFetch(() =>
    api.get<TopDonorsData>(`${BASE}/top-donors`, { ...periodParams(), limit: 10 }),
  )
  // Antrean = backlog saat ini: tanpa month/year; flag sumber ditentukan BFF.
  const queueUrl = () => {
    const selectedBranch = periodParams().branch
    return selectedBranch ? `${BASE}/queue?branch=${encodeURIComponent(selectedBranch)}` : `${BASE}/queue`
  }
  const queue = useFetch(() => api.get<QueueData>(queueUrl()), { cacheKey: queueUrl })

  // Status upload HC = total lembaga per bulan: hanya mengikuti filter tahun (bukan bulan/cabang).
  const hcUrl = () => `${BASE}/hc-status?year=${year.value}`
  const hcStatus = useFetch(() => api.get<HcStatusData>(hcUrl()), { cacheKey: hcUrl })

  /** top-donors 403 MENU_DENIED (D7) → widget disembunyikan, bukan error. */
  const topDonorsDenied = shallowRef(false)
  let topDonorsSeq = 0

  async function loadTopDonors() {
    const id = ++topDonorsSeq
    topDonorsDenied.value = false
    topDonors.data.value = null
    topDonors.updatedAt.value = null
    topDonors.loading.value = true
    topDonors.error.value = null
    try {
      const result = await api.get<TopDonorsData>(`${BASE}/top-donors`, {
        ...periodParams(),
        limit: 10,
      })
      if (id !== topDonorsSeq) return
      topDonors.data.value = result
      topDonors.updatedAt.value = new Date()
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

  /** `withHc=false` saat hanya bulan/cabang berubah (HC hanya bergantung pada tahun). */
  async function loadAll(withHc = true) {
    const active = withHc ? [...loaders, { key: 'status upload HC', f: hcStatus }] : loaders
    await Promise.all([...active.map(({ f }) => f.load()), loadTopDonors()])
    const failed = active.filter(({ f }) => f.error.value).map(({ key }) => key)
    if (topDonors.error.value) failed.push('top donatur')
    if (failed.length) {
      toast.error(`Gagal memuat: ${failed.join(', ')}`)
    }
  }

  async function reloadOne(f: { load: () => Promise<void> }) {
    await f.load()
  }

  const freshness = useDashboardFreshness([kpis, trend, composition, queue, hcStatus, topDonors], loadAll)

  watch([month, year, branch], (now, prev) => {
    void loadAll(now[1] !== prev[1])
  })

  return {
    ...freshness,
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
    hcStatus,
    loadAll,
    reloadOne,
    loadTopDonors,
  }
}

export const collectionDashboardKey: InjectionKey<ReturnType<typeof useCollectionDashboard>> = Symbol('collection-dashboard')
