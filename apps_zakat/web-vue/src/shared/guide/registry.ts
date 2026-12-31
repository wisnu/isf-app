import { shallowRef } from 'vue'

import type { GuideDef } from './types'

/**
 * Indeks panduan per nama route (id + `routes` alias). Konten dimuat lazy (`loadGuides()`,
 * dipanggil GuideLayer setelah login) agar tidak membebani bundle awal; reaktif sehingga
 * tombol "?" dan HelpHint ikut muncul setelah katalog termuat.
 */
const index = shallowRef<ReadonlyMap<string, GuideDef>>(new Map())
let loading: Promise<void> | null = null

export const SHELL_GUIDE_ID = 'shell'

export function loadGuides(): Promise<void> {
  loading ??= import('./catalog').then(({ CATALOG }) => {
    const map = new Map<string, GuideDef>()
    for (const def of CATALOG) {
      map.set(def.id, def)
      for (const r of def.routes ?? []) map.set(r, def)
    }
    index.value = map
  }).catch(() => {
    // Gagal memuat chunk (mis. offline): panduan opsional — coba lagi pada pemanggilan berikutnya.
    loading = null
  })
  return loading
}

export function getGuide(id: string | null | undefined): GuideDef | undefined {
  return id ? index.value.get(id) : undefined
}
