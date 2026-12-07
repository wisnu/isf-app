import { Users, ShieldCheck, Building } from 'lucide-vue-next'

import type { ModuleKpi } from '@/shared/components/module-dashboard/types'

/** KPI dashboard modul — jumlah record dari endpoint list yang sudah ada. */
export const appadminDashboardKpis: ModuleKpi[] = [
  { label: 'User', path: '/api/appadmin/users', menu_key: 'appadmin.users', to: '/appadmin/users', icon: Users },
  { label: 'Role', path: '/api/appadmin/roles', menu_key: 'appadmin.roles', to: '/appadmin/roles', icon: ShieldCheck },
  { label: 'Cabang', path: '/api/appadmin/branches', menu_key: 'appadmin.branch.list', to: '/appadmin/branches', icon: Building },
]
