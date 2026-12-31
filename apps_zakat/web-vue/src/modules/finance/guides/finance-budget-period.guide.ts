import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-budget-period',
  version: 1,
  title: 'Periode Anggaran',
  menu_key: 'finance.parameter.budget.period',
  steps: [
    {
      title: 'Tahun anggaran',
      body: 'Halaman ini menampilkan daftar tahun anggaran beserta statusnya (Buka atau Tutup) dan jumlah bulannya.',
    },
    {
      target: 'budget-period.add',
      placement: 'bottom',
      title: 'Tambah Tahun',
      body: 'Masukkan tahun (2000–2099). Sistem otomatis membuat 12 bulan untuk tahun tersebut.',
    },
    {
      target: 'budget-period.count',
      placement: 'bottom',
      title: 'Ringkasan',
      body: 'Menunjukkan jumlah tahun anggaran dan berapa yang berstatus terbuka.',
    },
    {
      target: 'budget-period.table',
      placement: 'top',
      title: 'Daftar periode',
      body: 'Kolom Jumlah Bulan berwarna peringatan bila tidak sama dengan 12 bulan.',
    },
  ],
} satisfies GuideDef
