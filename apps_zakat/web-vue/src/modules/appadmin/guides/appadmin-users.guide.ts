import type { GuideDef } from '@/shared/guide/types'

/** Pengaturan Akses — Manajemen User. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'appadmin-users',
  version: 1,
  title: 'Manajemen User',
  menu_key: 'appadmin.users',
  steps: [
    {
      title: 'Mengelola akun pengguna',
      body: 'Halaman ini mengatur akun, role, dan akses cabang pengguna. Semua perubahan langsung berlaku tanpa otorisasi, jadi periksa user yang dipilih sebelum menyimpan.',
    },
    {
      target: 'users.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut ID atau nama user, lalu saring menurut status Aktif atau Tidak Aktif.',
    },
    {
      target: 'users.table',
      placement: 'top',
      title: 'Tabel user',
      body: 'Kolom Akses Cabang berisi Tunggal (hanya Cabang Utama) atau Seluruh. Kolom Status juga menandai akun yang Terkunci.',
    },
    {
      target: 'users.row-actions',
      placement: 'left',
      title: 'Edit, password, dan status',
      body: 'Dari kolom Aksi Anda dapat mengubah data dan role, Reset Password, Paksa Logout, serta menonaktifkan user. Tindakan itu mengakhiri sesi user, sehingga ia harus login ulang. Akun sendiri tidak dapat diubah dari sini.',
      audience: { menu_key: 'appadmin.users.edit' },
    },
    {
      title: 'Limit Transaksi',
      body: 'Tombol Limit Transaksi pada kolom Aksi mengatur batas otorisasi otomatis user. Transaksi di bawah nilai limit diotorisasi otomatis. Nilai 0 berarti semua transaksi butuh persetujuan supervisor.',
      audience: { menu_key: 'appadmin.users.edit' },
    },
    {
      target: 'users.add',
      placement: 'bottom',
      title: 'Tambah user',
      body: 'Isi ID User Login, Nama Lengkap, Password minimal 8 karakter, dan Cabang Utama, lalu pilih role. User tanpa role tidak akan melihat menu apa pun.',
      audience: { menu_key: 'appadmin.users.create' },
    },
  ],
} satisfies GuideDef
