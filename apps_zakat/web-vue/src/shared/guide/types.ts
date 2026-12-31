import type { MenuKey } from '@/shared/constants/menu-keys'

/** Aksi menu dari `auth.menuActions` (lihat `usePermission`). */
export type MenuAction = 'view' | 'tambah' | 'edit' | 'hapus' | 'detail'

/**
 * Siapa yang melihat panduan/langkah. Disaring lewat hak menu, bukan kode role,
 * karena arti kode role berbeda antar-tenant. Hanya kenyamanan UI, bukan kontrol akses.
 */
export interface GuideAudience {
  /** Wajib punya menu ini (default: `GuideDef.menu_key`, bila ada). */
  menu_key?: MenuKey
  /** Wajib punya salah satu aksi ini pada menu tsb. */
  actions?: MenuAction[]
}

export interface GuideStep {
  /** Nilai atribut `data-guide` elemen target; kosong = kartu di tengah layar. */
  target?: string
  title: string
  /** Plain text (dirender lewat interpolasi + whitespace-pre-line, tanpa v-html). */
  body: string
  placement?: 'top' | 'bottom' | 'left' | 'right'
  audience?: GuideAudience
  only?: 'desktop' | 'mobile'
}

export interface GuideHint {
  title?: string
  body: string
}

export interface GuideDef {
  /** Nama route (mis. `finance-monitoring-authorization`) atau `shell` untuk tur kerangka aplikasi. */
  id: string
  /** Naikkan bila isi berubah berarti → panduan ditawarkan lagi. */
  version: number
  title: string
  /**
   * Route lain yang memakai panduan yang sama (mis. route `...-edit` yang memakai view yang sama
   * dengan `...-create`). Target langkah yang tidak ada di route tsb otomatis dilewati.
   */
  routes?: string[]
  /** Menu halaman; dipakai sebagai default `audience.menu_key` langkah. */
  menu_key?: MenuKey
  steps: GuideStep[]
  /** Petunjuk ditempat (ikon ⓘ) — kunci = id hint, dipakai `<HelpHint guide=".." hint="..">`. */
  hints?: Record<string, GuideHint>
}

export type GuideState = 'done' | 'dismissed'

export interface GuideProgress {
  v: 1
  seen: Record<string, { version: number; state: GuideState; at: string }>
}
