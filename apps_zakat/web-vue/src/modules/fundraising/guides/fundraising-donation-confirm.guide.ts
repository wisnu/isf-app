import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-donation-confirm',
  version: 1,
  title: 'Konfirmasi Transaksi Donasi',
  menu_key: 'fundraising.donation.confirm',
  steps: [
    {
      title: 'Konfirmasi Transaksi Donasi',
      body: 'Memeriksa transaksi donasi pada suatu periode, lalu memposting jurnalnya. Data tidak dimuat otomatis.',
    },
    {
      target: 'donation-confirm.filters',
      placement: 'bottom',
      title: 'Filter',
      body: 'Isi Tanggal Mulai dan Tanggal Akhir, pilih Cabang, dan bila perlu persempit dengan kategori pencarian, teks, keterangan, atau rentang nominal. Pengguna dengan akses semua cabang bisa mencentang Seluruh Cabang.',
    },
    {
      target: 'donation-confirm.show',
      placement: 'top',
      title: 'Tampilkan',
      body: 'Klik untuk memuat transaksi sesuai filter.',
    },
    {
      target: 'donation-confirm.pagination',
      placement: 'bottom',
      title: 'Paginasi',
      body: 'Jumlah transaksi dan tombol halaman ada di atas tabel.',
    },
    {
      target: 'donation-confirm.status',
      placement: 'bottom',
      title: 'Otorisasi dan Posting',
      body: 'Otorisasi: Terotorisasi atau Belum Otorisasi. Posting: Terposting atau Belum Posting ke buku besar.',
    },
    {
      target: 'donation-confirm.actions',
      placement: 'left',
      title: 'Aksi per baris',
      body: 'Sesuai hak akses: Detail, Hapus, Post Jurnal, Cetak Kwitansi, dan Ganti Donatur. Hapus dan Ganti Donatur hanya untuk transaksi yang belum diotorisasi dan belum diposting. Post Jurnal hanya untuk transaksi terotorisasi yang belum terposting.',
    },
  ],
} satisfies GuideDef
