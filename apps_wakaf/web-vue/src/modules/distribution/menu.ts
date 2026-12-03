import { Users } from 'lucide-vue-next'
import type { DomainConfig } from '@/shared/constants/domains'

// Portal wakaf belum punya modul Penyaluran (routes kosong) — domain ditampilkan terkunci.
export const distributionMenu: DomainConfig = {
  id: 'distribution',
  label: 'Program / Penyaluran',
  sub: 'Manajemen penerima manfaat & distribusi',
  icon: Users,
  locked: true,
  lockedBadge: 'Belum tersedia',
  defaultRoute: '/',
  groups: [],
}
