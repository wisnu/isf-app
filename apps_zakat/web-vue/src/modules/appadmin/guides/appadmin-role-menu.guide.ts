import type { GuideDef } from '@/shared/guide/types'

/** Pengaturan Akses — Mapping Role-Menu. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'appadmin-role-menu',
  version: 1,
  title: 'Mapping Role-Menu',
  menu_key: 'appadmin.role_menu',
  steps: [
    {
      title: 'Mengatur hak akses tiap role',
      body: 'Halaman ini menentukan menu dan aksi yang boleh dipakai setiap role. Satu perubahan berlaku untuk semua user dengan role tersebut.',
    },
    {
      target: 'role-menu.filters',
      placement: 'bottom',
      title: 'Pilih domain dan role',
      body: 'Persempit tampilan menurut Domain / Modul Aplikasi dan role, lalu klik Terapkan Filter. Filter hanya mengubah tampilan, bukan hak akses.',
    },
    {
      target: 'role-menu.matrix',
      placement: 'top',
      title: 'Matriks izin',
      body: 'Setiap kolom adalah role, dan setiap baris adalah aksi pada satu menu. Mencentang aksi selain List otomatis ikut mencentang List. Menghapus centang List menghapus semua aksi menu itu.',
    },
    {
      target: 'role-menu.actions',
      placement: 'bottom',
      title: 'Simpan, Discard, atau Refresh',
      body: 'Perubahan baru tersimpan setelah Anda klik Simpan Perubahan, dan langsung berlaku tanpa otorisasi. Discard mengembalikan centang ke kondisi terakhir tersimpan. Refresh memuat ulang data dan membuang perubahan yang belum disimpan.',
    },
    {
      title: 'Setelah disimpan',
      body: 'Menu di sidebar user baru menyesuaikan setelah ia logout lalu login lagi. Bila Anda bukan ADM, izin role milik sendiri dan role ADM tidak dapat Anda ubah.',
    },
  ],
} satisfies GuideDef
