import type { GuideDef } from '@/shared/guide/types'

/** Pengaturan Akses — List Cabang. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'appadmin-branches',
  version: 1,
  title: 'List Cabang',
  menu_key: 'appadmin.branch.list',
  steps: [
    {
      title: 'Data cabang organisasi',
      body: 'Halaman ini menampilkan cabang beserta tipe, cabang induk, dan statusnya. Perubahan langsung tersimpan tanpa otorisasi.',
    },
    {
      target: 'branches.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut kode atau nama cabang, lalu saring menurut status Aktif atau Tidak Aktif.',
    },
    {
      target: 'branches.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'branches.table',
      placement: 'top',
      title: 'Tabel cabang',
      body: 'Kolom Cabang Induk terisi untuk cabang yang berada di bawah cabang lain.',
    },
    {
      target: 'branches.row-actions',
      placement: 'left',
      title: 'Edit dan aktif/nonaktif',
      body: 'Ikon pensil mengubah data cabang; Kode Cabang tidak dapat diubah. Ikon daya menonaktifkan atau mengaktifkan cabang setelah konfirmasi. Cabang yang tidak aktif tidak muncul di pilihan cabang.',
      audience: { menu_key: 'appadmin.branch.edit' },
    },
    {
      target: 'branches.add',
      placement: 'bottom',
      title: 'Tambah Cabang',
      body: 'Kode Cabang, Nama Cabang, dan Tipe Cabang wajib diisi. Cabang Induk juga wajib untuk Cabang Pembantu, Gerai, dan Kantor Kas. Data Kantor boleh dikosongkan.',
      audience: { menu_key: 'appadmin.branch.create' },
    },
  ],
} satisfies GuideDef
