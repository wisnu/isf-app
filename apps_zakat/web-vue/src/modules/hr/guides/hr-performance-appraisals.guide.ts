import type { GuideDef } from '@/shared/guide/types'

/** HR — Penilaian Kinerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-performance-appraisals',
  version: 1,
  title: 'Penilaian Kinerja',
  menu_key: 'hr.performance.appraisals',
  steps: [
    {
      title: 'Daftar penilaian kinerja',
      body: 'Halaman ini mencatat penilaian kinerja (PA) karyawan per tahun. Tombol Buat Penilaian dipakai penilai untuk membuat penilaian baru.',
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
      body: 'Menunjukkan apakah karyawan yang dinilai sudah menanggapi hasil penilaiannya.',
    },
    {
      target: 'appraisal-list.add',
      placement: 'left',
      title: 'Buat penilaian',
      body: 'Memulai penilaian baru: pilih karyawan, isi periode, lalu beri nilai tiap indikator.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'appraisal-list.detail',
      placement: 'left',
      title: 'Lihat detail',
      body: 'Klik ikon mata untuk membuka rincian penilaian.',
    },
  ],
} satisfies GuideDef
