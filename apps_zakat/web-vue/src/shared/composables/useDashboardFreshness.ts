import { computed, onScopeDispose, type ShallowRef } from 'vue'

interface DashboardQuery {
  updatedAt: ShallowRef<Date | null>
  loading: ShallowRef<boolean>
  refreshing: ShallowRef<boolean>
}

export function useDashboardFreshness(
  queries: DashboardQuery[],
  reload: () => void,
  opts?: { staleMs?: number },
) {
  const staleMs = opts?.staleMs ?? 5 * 60 * 1000
  const updatedAt = computed(() => {
    const dates = queries.flatMap(q => q.updatedAt.value ? [q.updatedAt.value] : [])
    return dates.length ? new Date(Math.min(...dates.map(date => date.getTime()))) : null
  })
  const busy = computed(() => queries.some(q => q.loading.value || q.refreshing.value))

  function refreshIfStale() {
    if (updatedAt.value && Date.now() - updatedAt.value.getTime() > staleMs) reload()
  }

  function onVisibilityChange() {
    if (document.visibilityState === 'visible') refreshIfStale()
  }

  document.addEventListener('visibilitychange', onVisibilityChange)
  window.addEventListener('online', refreshIfStale)
  onScopeDispose(() => {
    document.removeEventListener('visibilitychange', onVisibilityChange)
    window.removeEventListener('online', refreshIfStale)
  })

  return { updatedAt, busy }
}
