import type { GuideDef } from '@/shared/guide/types'

/** HR — Program Pengembangan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-development-plans',
  version: 1,
  title: 'Program Pengembangan',
  menu_key: 'hr.development.plans',
  steps: [
    {
      title: 'Berkas program pengembangan',
      body: 'Halaman ini menyimpan berkas rencana pengembangan karyawan per tahun.',
    },
    {
      target: 'dev-plan.filters',
      placement: 'bottom',
      title: 'Cari dan filter tahun',
      body: 'Cari berdasarkan NIP atau nama, dan isi Tahun (4 angka) untuk membatasi periode.',
    },
    {
      target: 'dev-plan.pagination',
      placement: 'bottom',
      title: 'Jumlah data',
      body: 'Menampilkan rentang data dan jumlah total, beserta pengatur halaman.',
    },
    {
      target: 'dev-plan.files',
      placement: 'top',
      title: 'Berkas per baris',
      body: 'Kolom File menampilkan berkas Program Pengembangan dan versi Legal-nya yang sudah ada. Klik nama berkas untuk mengunduh.',
    },
    {
      target: 'dev-plan.upload',
      placement: 'left',
      title: 'Unggah File',
      body: 'Pilih Karyawan, Tahun Periode, Jenis File, Tanggal Dokumen, dan File (maks 10 MB). Template Program Pengembangan bisa diunduh di formulir ini. Berkas Legal hanya untuk HR, dan file langsung tersimpan.',
      audience: { actions: ['tambah', 'edit'] },
    },
  ],
} satisfies GuideDef
