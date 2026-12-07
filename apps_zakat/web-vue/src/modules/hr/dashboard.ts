import { Users, MapPin, GraduationCap, Network, CalendarClock } from 'lucide-vue-next'

import type { ModuleKpi } from '@/shared/components/module-dashboard/types'

/** KPI dashboard modul — jumlah record dari endpoint list yang sudah ada. */
export const hrDashboardKpis: ModuleKpi[] = [
  { label: 'Karyawan', path: '/api/hr/employees', menu_key: 'hr.employees', to: '/hr/employees', icon: Users },
  { label: 'Penempatan', path: '/api/hr/placements', menu_key: 'hr.placements', to: '/hr/placements', icon: MapPin },
  { label: 'Pelatihan', path: '/api/hr/trainings', menu_key: 'hr.trainings', to: '/hr/trainings', icon: GraduationCap },
  { label: 'Bidang Kerja', path: '/api/hr/master/work-units', menu_key: 'hr.master.work-unit', to: '/hr/master/work-units', icon: Network },
  { label: 'Pengajuan Cuti', path: '/api/hr/leave/requests', params: { stage: 'pending_review' }, menu_key: 'hr.leave.review', to: '/hr/leave/review', icon: CalendarClock, hint: 'Menunggu tinjauan', tone: 'warning' },
]
