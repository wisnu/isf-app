import type { GuideDef } from '@/shared/guide/types'

/** Pengaturan Akses — Manajemen Role. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'appadmin-roles',
  version: 1,
  title: 'Manajemen Role',
  menu_key: 'appadmin.roles',
  steps: [
    {
      title: 'Mengelola role',
      body: 'Role adalah peran yang diberikan kepada user. Halaman ini hanya mengatur data role; hak akses menunya diatur di Mapping Role-Menu.',
    },
    {
      target: 'roles.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut ID atau nama role, lalu saring menurut status Aktif atau Tidak Aktif.',
    },
    {
      target: 'roles.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Menunjukkan rentang data yang tampil dari total data. Ubah jumlah baris atau pindah halaman dari sini.',
    },
    {
      target: 'roles.table',
      placement: 'top',
      title: 'Tabel role',
      body: 'Kolom Jumlah User menunjukkan berapa user yang memakai role tersebut. Periksa angka ini sebelum menonaktifkan role.',
    },
    {
      target: 'roles.row-actions',
      placement: 'left',
      title: 'Edit dan aktif/nonaktif',
      body: 'Ikon pensil mengubah Nama Role dan Deskripsi; ID Role tidak dapat diubah. Ikon perisai menonaktifkan atau mengaktifkan role setelah konfirmasi.',
      audience: { menu_key: 'appadmin.roles.edit' },
    },
    {
      target: 'roles.add',
      placement: 'bottom',
      title: 'Tambah role',
      body: 'ID Role dan Nama Role wajib diisi, dan ID Role tidak boleh sama dengan yang sudah ada. Data langsung tersimpan.',
      audience: { menu_key: 'appadmin.roles.create' },
    },
  ],
} satisfies GuideDef
