import { ref, shallowRef } from 'vue'

import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'

import type { MustahiqLookupItem, ProgramLookupItem } from './types'

/** Lookup mustahiq & program (remote search) untuk form kunjungan. */
export function useMonitoringVisitLookups(getMustahiqId: () => number | null) {
  const toast = useToast()

  const mustahiqOptions = ref<MustahiqLookupItem[]>([])
  const programOptions = ref<ProgramLookupItem[]>([])
  const loadingMustahiq = shallowRef(false)
  const loadingPrograms = shallowRef(false)

  async function loadMustahiq(search: string) {
    loadingMustahiq.value = true
    try {
      const params = new URLSearchParams({ search })
      const res = await api.get<{ items: MustahiqLookupItem[] }>(
        `/api/distribution/monitoring-visits/lookup/mustahiq?${params}`,
      )
      mustahiqOptions.value = res.items
    } catch (e) {
      toast.add({
        severity: 'error',
        summary: 'Gagal',
        detail: 'Gagal memuat daftar mustahiq',
        life: 3000,
      })
    } finally {
      loadingMustahiq.value = false
    }
  }

  async function loadPrograms(search: string) {
    const mustahiqId = getMustahiqId()
    if (!mustahiqId) {
      programOptions.value = []
      return
    }
    loadingPrograms.value = true
    try {
      const params = new URLSearchParams({
        mustahiq_id: String(mustahiqId),
        search,
      })
      const res = await api.get<{ items: ProgramLookupItem[] }>(
        `/api/distribution/monitoring-visits/lookup/programs?${params}`,
      )
      programOptions.value = res.items
    } catch (e) {
      toast.add({
        severity: 'error',
        summary: 'Gagal',
        detail: 'Gagal memuat daftar program',
        life: 3000,
      })
    } finally {
      loadingPrograms.value = false
    }
  }

  function resetLookups() {
    mustahiqOptions.value = []
    programOptions.value = []
  }

  return {
    mustahiqOptions,
    programOptions,
    loadingMustahiq,
    loadingPrograms,
    loadMustahiq,
    loadPrograms,
    resetLookups,
  }
}
