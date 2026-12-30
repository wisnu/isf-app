import type { GuideDef } from '@/shared/guide/types'

/** HR — File Legal PA. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-performance-legal-files',
  version: 1,
  title: 'File Legal PA',
  menu_key: 'hr.performance.legal-files',
  steps: [
    {
      title: 'Berkas legal penilaian',
      body: 'Halaman ini mengelola file PDF legal (yang sudah ditandatangani) untuk tiap penilaian kinerja. Semua pengguna dapat mengunduh bila file tersedia.',
    },
    {
      target: 'legal-file.filters',
      placement: 'bottom',
      title: 'Cari dan filter tahun',
      body: 'Cari berdasarkan NIP atau nama, dan isi Tahun (4 angka).',
    },
    {
      target: 'legal-file.pagination',
      placement: 'bottom',
      title: 'Jumlah data',
      body: 'Menampilkan rentang data dan jumlah total, beserta pengatur halaman.',
    },
    {
      target: 'legal-file.table',
      placement: 'bottom',
      title: 'Status file',
      body: 'Kolom File Legal menunjukkan Tersedia atau Belum ada untuk tiap penilaian.',
    },
    {
      target: 'legal-file.actions',
      placement: 'left',
      title: 'Unduh dan unggah',
      body: 'Ikon unduh muncul bila file sudah ada. Ikon unggah (khusus HR) menambah atau mengganti file; format harus .pdf, maksimal 10 MB.',
    },
  ],
} satisfies GuideDef
