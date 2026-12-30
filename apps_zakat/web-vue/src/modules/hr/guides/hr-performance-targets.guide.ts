import type { GuideDef } from '@/shared/guide/types'

/** HR — Sasaran Kerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-performance-targets',
  version: 1,
  title: 'Sasaran Kerja',
  menu_key: 'hr.performance.targets',
  steps: [
    {
      title: 'Berkas sasaran kerja',
      body: 'Halaman ini menyimpan berkas sasaran kerja dan capaian karyawan per tahun. Yang dikelola di sini adalah file yang diunggah, bukan isian nilai.',
    },
    {
      target: 'target.filters',
      placement: 'bottom',
      title: 'Cari dan filter tahun',
      body: 'Cari berdasarkan NIP atau nama, dan isi Tahun (4 angka) untuk membatasi periode.',
    },
    {
      target: 'target.pagination',
      placement: 'bottom',
      title: 'Jumlah data',
      body: 'Menampilkan rentang data dan jumlah total, beserta pengatur halaman.',
    },
    {
      target: 'target.files',
      placement: 'top',
      title: 'Berkas per baris',
      body: 'Kolom File menampilkan berkas Sasaran Kerja, Pencapaian, dan versi Legal-nya yang sudah ada. Klik nama berkas untuk mengunduh.',
    },
    {
      target: 'target.upload',
      placement: 'left',
      title: 'Unggah File',
      body: 'Pilih Karyawan, Tahun Periode, Jenis File, Tanggal Dokumen, dan File (maks 10 MB); template Sasaran Kerja bisa diunduh di formulir ini. Pencapaian baru bisa diunggah setelah Sasaran Kerja tahun itu ada. Berkas Legal hanya untuk HR, dan file langsung tersimpan.',
      audience: { actions: ['tambah', 'edit'] },
    },
  ],
} satisfies GuideDef
