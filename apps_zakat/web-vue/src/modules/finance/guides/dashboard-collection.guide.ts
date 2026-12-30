import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'dashboard-collection',
  version: 1,
  title: 'Dashboard Penghimpunan',
  menu_key: 'dashboard.collection',
  steps: [
    {
      title: 'Ringkasan penghimpunan ZIS',
      body: 'Halaman ini menampilkan realisasi, target, komposisi dana, donatur, dan antrean kerja penghimpunan. Tiap panel dimuat sendiri-sendiri.',
    },
    {
      target: 'dashboard-collection.header',
      placement: 'bottom',
      title: 'Waktu pembaruan',
      body: 'Di bawah judul tertera kapan data terakhir diperbarui.',
    },
    {
      target: 'dashboard-collection.panels',
      placement: 'top',
      title: 'Filter dan panel',
      body: 'Pilih bulan, tahun, dan Cabang (bila Anda punya akses semua cabang); Refresh memuat ulang semua panel. Di bawahnya ada realisasi dan Capaian Target Tahunan, Antrean Kerja, Status Upload HC, Tren 12 Bulan, dan Komposisi per Dana. Top 10 Donatur hanya tampil bila Anda punya akses ke laporannya.',
    },
  ],
} satisfies GuideDef
