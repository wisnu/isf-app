import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-coa',
  version: 1,
  title: 'Chart of Accounts',
  menu_key: 'finance.coa',
  steps: [
    {
      title: 'Daftar akun perkiraan',
      body: 'Halaman ini menampilkan daftar akun (COA) beserta tipe, induk, dan sifatnya (Detail atau Grup). Perubahan akun diajukan lewat otorisasi supervisor.',
    },
    {
      target: 'coa.filters',
      placement: 'bottom',
      title: 'Saring dan cari',
      body: 'Klik tipe akun untuk menyaring, pilih Semua/Detail/Grup, atau cari kode dan nama. Tombol Clear menghapus semua saringan.',
    },
    {
      target: 'coa.pagination',
      placement: 'bottom',
      title: 'Halaman dan jumlah akun',
      body: 'Menampilkan "X–Y dari Z akun" sesuai saringan. Ubah jumlah baris per halaman di sini.',
    },
    {
      target: 'coa.table',
      placement: 'top',
      title: 'Tabel akun',
      body: 'Akun Grup tebal dan menjorok sesuai tingkatnya. Akun bertanda "Sistem" tidak bisa diubah atau dihapus. Ikon pensil mengubah nama, ikon tempat sampah mengajukan penghapusan.',
    },
    {
      target: 'coa.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Unduh daftar akun ke file Excel. Tombol aktif setelah data termuat.',
    },
    {
      target: 'coa.add',
      placement: 'bottom',
      title: 'Tambah Rekening',
      body: 'Membuka formulir akun baru. Pengajuan baru berlaku setelah disetujui.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
