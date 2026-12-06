import { BriefcaseBusiness } from 'lucide-vue-next'
import type { DomainConfig } from '@/shared/constants/domains'

// Fondasi domain HR & Kepegawaian (Grup 9 — ADR-0003).
// Grup & item menu operasional ditambahkan oleh Grup 4–8.
export const hrMenu: DomainConfig = {
  id: 'hr',
  label: 'HR & Kepegawaian',
  sub: 'Karyawan, kehadiran, cuti & penggajian',
  icon: BriefcaseBusiness,
  locked: false,
  defaultRoute: '/hr',
  groups: [],
}
