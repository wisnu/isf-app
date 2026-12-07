import { Inbox, Send, Package, PackageCheck, PenLine } from 'lucide-vue-next'

import type { ModuleKpi } from '@/shared/components/module-dashboard/types'

/** KPI dashboard modul — jumlah record dari endpoint list yang sudah ada. */
export const generalaffairDashboardKpis: ModuleKpi[] = [
  { label: 'Dokumen Masuk', path: '/api/generalaffair/document/incoming', menu_key: 'generalaffair.document.incoming', to: '/generalaffair/document/incoming', icon: Inbox },
  { label: 'Dokumen Keluar', path: '/api/generalaffair/document/outgoing', menu_key: 'generalaffair.document.outgoing', to: '/generalaffair/document/outgoing', icon: Send },
  { label: 'Aset Tetap', path: '/api/generalaffair/assets', menu_key: 'generalaffair.asset.list', to: '/generalaffair/asset/list', icon: Package },
  { label: 'Aset Pending', path: '/api/generalaffair/assets/pending', menu_key: 'generalaffair.asset.list', to: '/generalaffair/asset/list', icon: PackageCheck, hint: 'Menunggu otorisasi', tone: 'warning' },
  { label: 'Item ATK', path: '/api/generalaffair/stationery/items', menu_key: 'generalaffair.parameter.stationery-item', to: '/generalaffair/parameter/stationery-item', icon: PenLine },
]
