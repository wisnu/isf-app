import type { FunctionalComponent } from 'vue'

import type { QueryParams } from '@/shared/api/client'
import type { MenuKey } from '@/shared/constants/menu-keys'

/**
 * KPI hitungan (jumlah record) di dashboard modul. Diambil dari endpoint list
 * yang sudah ada (pagination.total) — tidak butuh endpoint agregasi baru.
 * Kartu hanya tampil bila user punya akses `menu_key` (BFF tetap menegakkan RBAC).
 */
export interface ModuleKpi {
  label: string
  /** Path BFF endpoint list, mis. `/api/distribution/proposal`. */
  path: string
  /** Filter tambahan (mis. `{ stage: 'pending_review' }`); fungsi bila bergantung tanggal hari ini. */
  params?: QueryParams | (() => QueryParams)
  menu_key: MenuKey | string
  /** Halaman tujuan saat kartu diklik. */
  to: string
  icon: FunctionalComponent
  hint?: string
  /** `warning` untuk antrean yang butuh tindakan (pending/menunggu persetujuan). */
  tone?: 'default' | 'warning'
}
