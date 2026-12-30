import type { GuideDef } from '@/shared/guide/types'

/** HR — Tinjauan PA. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-performance-appraisal-reviews',
  version: 1,
  title: 'Tinjauan PA',
  menu_key: 'hr.performance.appraisal-reviews',
  steps: [
    {
      title: 'Daftar penilaian kinerja',
      body: 'Halaman ini dipakai karyawan untuk meninjau hasil penilaian kinerjanya dan memberi tanggapan. Pilih penilaian lalu buka detailnya.',
    },
    {
      target: 'appraisal-list.filters',
      placement: 'bottom',
      title: 'Cari dan filter tahun',
      body: 'Cari berdasarkan NIP atau nama, dan isi Tahun (4 angka) untuk membatasi periode.',
    },
    {
      target: 'appraisal-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data',
      body: 'Menampilkan rentang data dan jumlah total, beserta pengatur halaman.',
    },
    {
      target: 'appraisal-list.table',
      placement: 'bottom',
      title: 'Nilai dan skala',
      body: 'Nilai adalah total nilai penilaian dan Skala adalah kategorinya.',
    },
    {
      target: 'appraisal-list.opinion',
      placement: 'top',
      title: 'Tanggapan karyawan',
      body: 'Menunggu tanggapan berarti karyawan yang dinilai belum menanggapi. Setelah ditanggapi, isinya Setuju, Setuju dengan catatan, atau Tidak setuju.',
    },
    {
      target: 'appraisal-list.detail',
      placement: 'left',
      title: 'Lihat detail',
      body: 'Klik ikon mata untuk membuka rincian penilaian.',
    },
  ],
} satisfies GuideDef
