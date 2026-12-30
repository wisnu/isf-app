import type { GuideDef } from '@/shared/guide/types'

/** HR — Parameter Kinerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-performance-parameters',
  version: 1,
  title: 'Parameter Kinerja',
  menu_key: 'hr.performance.parameters',
  steps: [
    {
      title: 'Master parameter penilaian',
      body: 'Halaman ini berisi daftar parameter (faktor) yang dipakai untuk menilai kinerja karyawan. Parameter tersusun bertingkat: ada induk dan ada indikator yang benar-benar dinilai.',
    },
    {
      target: 'perf-param.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari berdasarkan kode atau nama, dan saring menurut status Aktif atau Non-Aktif.',
    },
    {
      target: 'perf-param.pagination',
      placement: 'bottom',
      title: 'Jumlah data',
      body: 'Menampilkan rentang data dan jumlah total. Gunakan tombol halaman atau ubah jumlah baris per halaman.',
    },
    {
      target: 'perf-param.table',
      placement: 'bottom',
      title: 'Kolom tabel',
      body: 'Induk menunjukkan parameter di atasnya dan Level kedalamannya. Kolom Indikator bernilai Ya bila parameter itu langsung dinilai (level detail).',
    },
    {
      target: 'perf-param.add',
      placement: 'left',
      title: 'Tambah parameter',
      body: 'Isi Kode, Nama, induk (opsional), Status, dan apakah parameter ini Indikator (level detail).',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'perf-param.actions',
      placement: 'left',
      title: 'Aksi baris',
      body: 'Ikon daya mengaktifkan atau menonaktifkan parameter, pensil untuk mengubah, dan tempat sampah untuk menghapus.',
      audience: { actions: ['edit', 'hapus'] },
    },
  ],
} satisfies GuideDef
