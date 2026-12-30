import { computed, shallowRef } from 'vue'
import { acceptHMRUpdate, defineStore } from 'pinia'

import { useAuthStore } from '@/app/stores/auth.store'
import { findTarget } from '@/shared/guide/dom'
import { emptyProgress, isSeen, markSeen, OFFERS_KEY, parseProgress, progressKey } from '@/shared/guide/progress'
import { getGuide, SHELL_GUIDE_ID } from '@/shared/guide/registry'
import type { GuideDef, GuideProgress, GuideState, GuideStep } from '@/shared/guide/types'
import { eligibleSteps, presentSteps } from '@/shared/guide/visibility'
import { todayIso } from '@/shared/utils/date'

interface ActiveTour {
  def: GuideDef
  steps: GuideStep[]
}

/**
 * Panduan di halaman: tur aktif, status "sudah dilihat" (localStorage per tenant + user),
 * dan saklar tawaran otomatis (per perangkat). Konten: `shared/guide/registry.ts`.
 */
export const useGuideStore = defineStore('guide', () => {
  const auth = useAuthStore()

  const storageKey = shallowRef<string | null>(null)
  const progress = shallowRef<GuideProgress>(emptyProgress())
  const offersEnabled = shallowRef(localStorage.getItem(OFFERS_KEY) !== '0')
  /** Tawaran yang ditutup (X) di sesi ini — muncul lagi setelah reload/login berikutnya. */
  const snoozed = shallowRef<Set<string>>(new Set())

  const active = shallowRef<ActiveTour | null>(null)
  const index = shallowRef(0)
  const step = computed(() => active.value?.steps[index.value] ?? null)

  /** Dipanggil saat user/tenant berubah (GuideLayer). */
  function bind(tenantId: string | null, username: string | null) {
    active.value = null
    snoozed.value = new Set()
    if (!tenantId || !username) {
      storageKey.value = null
      progress.value = emptyProgress()
      return
    }
    storageKey.value = progressKey(tenantId, username)
    progress.value = parseProgress(localStorage.getItem(storageKey.value))
  }

  function save(next: GuideProgress) {
    progress.value = next
    if (storageKey.value) localStorage.setItem(storageKey.value, JSON.stringify(next))
  }

  function seen(def: GuideDef): boolean {
    return isSeen(progress.value, def)
  }

  function mark(def: GuideDef, state: GuideState) {
    save(markSeen(progress.value, def, state, todayIso()))
  }

  /** Panduan yang punya langkah untuk user ini (abaikan keberadaan elemen). */
  function available(id: string | null | undefined, isDesktop: boolean): GuideDef | undefined {
    const def = getGuide(id)
    if (!def) return undefined
    return eligibleSteps(def, { menuActions: auth.menuActions, isDesktop }).length ? def : undefined
  }

  /** Panduan yang layak ditawarkan: tur shell lebih dulu, lalu panduan halaman. */
  function offerFor(routeName: string | null | undefined, isDesktop: boolean): GuideDef | undefined {
    if (!offersEnabled.value || active.value || !storageKey.value) return undefined
    for (const id of [SHELL_GUIDE_ID, routeName]) {
      const def = available(id, isDesktop)
      if (def && !seen(def) && !snoozed.value.has(def.id)) return def
    }
    return undefined
  }

  /** Mulai tur; `false` bila tidak ada langkah yang bisa ditampilkan di layar ini. */
  function start(id: string, isDesktop: boolean): boolean {
    const def = getGuide(id)
    if (!def) return false
    const steps = presentSteps(
      eligibleSteps(def, { menuActions: auth.menuActions, isDesktop }),
      (t) => findTarget(t) !== null,
    )
    if (!steps.length) return false
    index.value = 0
    active.value = { def, steps }
    return true
  }

  function next() {
    if (!active.value) return
    if (index.value < active.value.steps.length - 1) index.value++
    else finish('done')
  }

  function prev() {
    if (index.value > 0) index.value--
  }

  /** Selesai/ditutup → tidak ditawarkan lagi untuk versi ini (tetap bisa dibuka dari tombol "?"). */
  function finish(state: GuideState) {
    if (active.value) mark(active.value.def, state)
    active.value = null
  }

  /** Route berubah di tengah tur (mis. tombol Back browser): hentikan tanpa mencatat. */
  function abort() {
    active.value = null
  }

  function skipOffer(def: GuideDef) {
    mark(def, 'dismissed')
  }

  function snoozeOffer(def: GuideDef) {
    snoozed.value = new Set([...snoozed.value, def.id])
  }

  function setOffersEnabled(on: boolean) {
    offersEnabled.value = on
    localStorage.setItem(OFFERS_KEY, on ? '1' : '0')
  }

  /** Lupakan semua status "sudah dilihat" user ini; tawaran dinyalakan lagi. */
  function reset() {
    save(emptyProgress())
    snoozed.value = new Set()
    setOffersEnabled(true)
  }

  return {
    progress, offersEnabled, active, index, step,
    bind, seen, available, offerFor, start, next, prev, finish, abort,
    skipOffer, snoozeOffer, setOffersEnabled, reset,
  }
})

if (import.meta.hot) {
  import.meta.hot.accept(acceptHMRUpdate(useGuideStore, import.meta.hot))
}
