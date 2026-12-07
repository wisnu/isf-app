import { Users, Building2, FileText, Handshake, Repeat, Sparkles } from 'lucide-vue-next'

import type { ModuleKpi } from '@/shared/components/module-dashboard/types'

/** KPI dashboard modul — jumlah record dari endpoint list yang sudah ada. */
export const distributionDashboardKpis: ModuleKpi[] = [
  { label: 'Mustahiq Individu', path: '/api/distribution/mustahiq/personal', menu_key: 'distribution.mustahiq.personal', to: '/distribution/mustahiq/personal', icon: Users },
  { label: 'Mustahiq Lembaga', path: '/api/distribution/mustahiq/corporate', menu_key: 'distribution.mustahiq.corporate', to: '/distribution/mustahiq/corporate', icon: Building2 },
  { label: 'Proposal Bantuan Dana', path: '/api/distribution/proposal', menu_key: 'distribution.proposal.list', to: '/distribution/proposal', icon: FileText },
  { label: 'Mitra', path: '/api/distribution/partner', menu_key: 'distribution.partner.list', to: '/distribution/partner', icon: Handshake },
  { label: 'Program Rutin', path: '/api/distribution/regular-program', menu_key: 'distribution.program.regular', to: '/distribution/program/regular', icon: Repeat },
  { label: 'Program Non Rutin', path: '/api/distribution/non-regular-program', menu_key: 'distribution.program.non-regular', to: '/distribution/program/non-regular', icon: Sparkles },
]
