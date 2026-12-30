import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-dashboard',
  version: 1,
  title: 'Dashboard Penyaluran',
  steps: [
    {
      title: 'Ringkasan kerja penyaluran',
      body: 'Kartu di bagian atas menunjukkan jumlah data tiap menu yang boleh Anda buka; klik kartunya untuk masuk ke menu itu. Di bawahnya ada Posisi Penyaluran per Memo bila Anda punya akses ke menu memo.',
    },
    {
      // Hanya ada bila user tidak punya akses memo (papan memo tidak tampil).
      target: 'dist-dashboard.kpis',
      title: 'Kartu ringkasan dan favorit',
      body: 'Klik kartu untuk membuka menunya. Menu yang Anda tandai bintang di sidebar tampil di Akses Favorit.',
    },
    {
      target: 'dist-dashboard.pipeline-filters',
      title: 'Pilih periode dan jenis memo',
      body: 'Atur periode dan jenis memo di sini; papan langsung menyesuaikan. Awalnya papan memuat 1 tahun terakhir. Klik Muat ulang untuk mengambil data terbaru.',
    },
    {
      target: 'dist-dashboard.pipeline-summary',
      title: 'Nilai yang belum selesai',
      body: 'Lihat total dana memo yang belum direalisasi di sini. Penanda memo lebih dari 90 hari dan lebih realisasi bisa diklik untuk menyaring papan.',
    },
    {
      target: 'dist-dashboard.pipeline-board',
      placement: 'top',
      title: 'Baca papan dari kiri ke kanan',
      body: 'Memo berarti belum ada realisasi, dan Realisasi Sebagian berarti nilainya belum penuh. Menunggu LPJ berisi memo yang realisasi piutangnya belum ada LPJ-nya. Klik kartu untuk melihat rinciannya.',
    },
  ],
} satisfies GuideDef
