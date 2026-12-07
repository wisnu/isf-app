import { Building2, User, UserCheck, HandCoins, Receipt } from 'lucide-vue-next'

import { toIsoDate, todayIso } from '@/shared/utils/date'
import type { ModuleKpi } from '@/shared/components/module-dashboard/types'

/** Endpoint konfirmasi donasi wajib rentang tanggal: awal bulan s.d. hari ini. */
function monthToDate() {
  const now = new Date()
  return { begin_date: toIsoDate(new Date(now.getFullYear(), now.getMonth(), 1)), end_date: todayIso() }
}

/** KPI dashboard modul — jumlah record dari endpoint list yang sudah ada. */
export const fundraisingDashboardKpis: ModuleKpi[] = [
  { label: 'Donatur Korporat', path: '/api/fundraising/donors/corporate', menu_key: 'fundraising.donor.corporate', to: '/fundraising/donors/corporate', icon: Building2 },
  { label: 'Donatur Individu', path: '/api/fundraising/donors/individual', menu_key: 'fundraising.donor.individual', to: '/fundraising/donors/individual', icon: User },
  { label: 'Donatur Korporat Pending', path: '/api/fundraising/donors/corporate/pending', menu_key: 'fundraising.donor.corporate', to: '/fundraising/donors/corporate', icon: UserCheck, hint: 'Menunggu persetujuan', tone: 'warning' },
  { label: 'Donatur Individu Pending', path: '/api/fundraising/donors/individual/pending', menu_key: 'fundraising.donor.individual', to: '/fundraising/donors/individual', icon: UserCheck, hint: 'Menunggu persetujuan', tone: 'warning' },
  { label: 'Konfirmasi Donasi', path: '/api/fundraising/donation-confirm', params: monthToDate, menu_key: 'fundraising.donation.confirm', to: '/fundraising/donation-confirm', icon: HandCoins, hint: 'Bulan berjalan' },
  { label: 'Bukti Setor Zakat', path: '/api/fundraising/bsz', menu_key: 'fundraising.donation.bsz', to: '/fundraising/bsz', icon: Receipt },
]
