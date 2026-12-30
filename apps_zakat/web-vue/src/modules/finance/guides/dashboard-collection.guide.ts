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
      body: 'Di bawah judul tertera kapan data terakhir diperbarui. Filter dan panel-panel di bawahnya mengikuti tampilan yang tersedia di halaman ini.',
    },
  ],
} satisfies GuideDef
