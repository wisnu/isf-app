import type { GuideDef } from '@/shared/guide/types'

/** HR — Dashboard modul. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-dashboard',
  version: 1,
  title: 'Dashboard HR & Kepegawaian',
  steps: [
    {
      title: 'Halaman awal modul HR',
      body: 'Halaman ini merangkum jumlah data utama modul HR dan menjadi jalan pintas ke halaman terkait. Isinya mengikuti menu yang boleh Anda buka.',
    },
    {
      target: 'hr-dashboard.kpis',
      placement: 'bottom',
      title: 'Kartu ringkasan',
      body: 'Kartu di bagian atas menampilkan jumlah data Karyawan, Penempatan, Pelatihan, dan Bidang Kerja, serta Pengajuan Cuti yang menunggu tinjauan. Klik kartu untuk membuka halamannya. Kartu tanpa hak akses tidak ditampilkan.',
    },
    {
      title: 'Akses Favorit',
      body: 'Bagian Akses Favorit memuat menu HR yang Anda tandai dengan ★ di sidebar. Klik ★ pada kartunya untuk menghapusnya dari daftar ini.',
    },
  ],
} satisfies GuideDef
