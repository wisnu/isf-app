import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-general-create',
  version: 1,
  title: 'Input Transaksi Umum',
  menu_key: 'finance.transactions.general',
  steps: [
    {
      title: 'Membuat transaksi umum',
      body: 'Halaman ini membuat transaksi umum berupa dua atau lebih baris mutasi debet/kredit. Transaksi hanya bisa disimpan bila debet dan kredit sudah balance.',
    },
    {
      target: 'general-transaction.header',
      placement: 'right',
      title: 'Header transaksi',
      body: 'Isi Tanggal Transaksi dan Keterangan Transaksi (wajib). No. Referensi / Cek / Kwitansi opsional.',
    },
    {
      target: 'general-transaction.add-items',
      placement: 'bottom',
      title: 'Tambah item',
      body: 'Pilih jenis item: Kas / Bank, Penyaluran Dana, Penghimpunan Dana, atau GL Accounting. Reset Detail menghapus semua item.',
    },
    {
      target: 'general-transaction.items',
      placement: 'top',
      title: 'Detail transaksi',
      body: 'Tiap baris menampilkan jenis, referensi, mutasi (Debet atau Kredit), jumlah, dan keterangan. Ikon pensil mengubah, ikon tong sampah menghapus.',
    },
    {
      target: 'general-transaction.summary',
      placement: 'left',
      title: 'Ringkasan & balance',
      body: 'Menunjukkan Total Debet, Total Kredit, dan Selisih. Penanda Balance harus hijau sebelum transaksi bisa disimpan.',
    },
    {
      target: 'general-transaction.submit',
      placement: 'top',
      title: 'Simpan Transaksi',
      body: 'Aktif bila ada minimal 2 item dan sudah balance. Transaksi dikirim untuk otorisasi.',
    },
  ],
} satisfies GuideDef
