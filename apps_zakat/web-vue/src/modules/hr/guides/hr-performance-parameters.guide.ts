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
      title: 'Tambah Parameter',
      body: 'Isi Kode dan Nama (wajib), Induk, Deskripsi, Status, dan Indikator (level detail). Induk harus parameter kelompok, bukan Indikator. Simpan langsung menyimpan data, tanpa Otorisasi.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'perf-param.actions',
      placement: 'left',
      title: 'Aksi baris',
      body: 'Ikon daya langsung mengaktifkan atau menonaktifkan parameter. Pensil untuk mengubah, tempat sampah untuk menghapus. Parameter yang masih dipakai tidak bisa dihapus.',
      audience: { actions: ['edit', 'hapus'] },
    },
  ],
} satisfies GuideDef
