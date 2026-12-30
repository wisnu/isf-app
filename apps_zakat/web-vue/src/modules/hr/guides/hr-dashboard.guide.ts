import type { GuideDef } from '@/shared/guide/types'

/** HR — Dashboard modul. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-dashboard',
  version: 1,
  title: 'Dashboard HR & Kepegawaian',
  steps: [
    {
      title: 'Halaman awal modul HR',
      body: 'Halaman ini merangkum jumlah data utama modul HR dan menjadi jalan pintas ke halaman terkait.',
    },
    {
      target: 'hr-dashboard.kpis',
      placement: 'bottom',
      title: 'Kartu ringkasan',
      body: 'Tiap kartu menampilkan jumlah data (mis. Karyawan, Penempatan, Pelatihan, Bidang Kerja, Pengajuan Cuti yang menunggu tinjauan). Klik kartu untuk membuka halamannya. Kartu hanya muncul untuk menu yang Anda punya aksesnya.',
    },
  ],
} satisfies GuideDef
