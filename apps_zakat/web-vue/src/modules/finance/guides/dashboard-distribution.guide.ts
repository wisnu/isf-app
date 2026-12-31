import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'dashboard-distribution',
  version: 1,
  title: 'Dashboard Penyaluran',
  menu_key: 'dashboard.distribution',
  steps: [
    {
      title: 'Ringkasan penyaluran',
      body: 'Halaman ini merangkum penyaluran dana pada satu periode: total disalurkan, jumlah mustahiq, dan antrean otorisasi.',
    },
    {
      target: 'dashboard-distribution.filters',
      placement: 'bottom',
      title: 'Cabang dan periode',
      body: 'Pilih Cabang dan Bulan/Tahun untuk mengganti data yang ditampilkan.',
    },
    {
      target: 'dashboard-distribution.kpi',
      placement: 'bottom',
      title: 'Kartu ringkasan',
      body: 'Total Penyaluran, Mustahiq, dan Pending Otorisasi (pengajuan yang menunggu persetujuan).',
    },
    {
      target: 'dashboard-distribution.widgets',
      placement: 'top',
      title: 'Anggaran dan memo',
      body: 'Kemajuan realisasi anggaran, dan daftar memo terbaru di sebelahnya.',
    },
  ],
} satisfies GuideDef
