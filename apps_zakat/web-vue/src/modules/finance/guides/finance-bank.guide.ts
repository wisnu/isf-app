import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-bank',
  version: 1,
  title: 'Rekening Bank',
  menu_key: 'finance.bank',
  steps: [
    {
      title: 'Daftar rekening bank',
      body: 'Halaman ini menampilkan rekening bank milik LAZ beserta saldonya. Penambahan, perubahan, dan penghapusan rekening diajukan lewat Otorisasi dan baru berlaku setelah disetujui supervisor.',
    },
    {
      target: 'bank-list.add',
      placement: 'bottom',
      title: 'Tambah Rekening',
      body: 'Membuka formulir rekening bank baru. Permintaan dikirim ke Otorisasi.',
    },
    {
      target: 'bank-list.stats',
      placement: 'bottom',
      title: 'Ringkasan',
      body: 'Total Saldo IDR dan Jumlah Rekening yang cocok dengan pencarian saat ini.',
    },
    {
      target: 'bank-list.toolbar',
      placement: 'bottom',
      title: 'Cari rekening',
      body: 'Ketik kode, nama rekening, atau nama bank untuk menyaring daftar.',
    },
    {
      target: 'bank-list.pagination',
      placement: 'bottom',
      title: 'Navigasi halaman',
      body: 'Jumlah rekening dan pilihan halaman ada di atas tabel. Anda bisa mengganti jumlah baris per halaman.',
    },
    {
      target: 'bank-list.actions',
      placement: 'left',
      title: 'Ubah atau hapus',
      body: 'Gunakan ikon pensil untuk mengubah rekening dan ikon tempat sampah untuk menghapusnya. Keduanya membuka jendela konfirmasi, lalu dikirim ke Otorisasi dengan tombol Submit Otorisasi.',
    },
  ],
} satisfies GuideDef
