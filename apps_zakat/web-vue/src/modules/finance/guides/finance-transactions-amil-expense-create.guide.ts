import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-amil-expense-create',
  version: 1,
  title: 'Input Pengeluaran Amil',
  menu_key: 'finance.transactions.amil_expense',
  steps: [
    {
      title: 'Mencatat pengeluaran amil',
      body: 'Halaman ini mencatat pengeluaran dana amil: isi header, tambahkan baris akun beban, lalu kirim untuk persetujuan.',
    },
    {
      target: 'amil-expense.header',
      placement: 'right',
      title: 'Header pengeluaran',
      body: 'Isi Tanggal Transaksi dan sumber pembayaran. Pengguna dengan akses lintas cabang juga memilih Cabang. Keterangan Umum, Dibayarkan Kepada, dan Diterima Dari opsional.',
    },
    {
      target: 'amil-expense.payment',
      placement: 'right',
      title: 'Jenis pembayaran',
      body: 'Pilih Kas Kecil, Kas Cabang, atau Bank, lalu pilih rekeningnya (wajib). Untuk Bank tersedia isian No. Cek / Referensi dan Nilai Kurs; untuk kas tersedia No. Kwitansi.',
    },
    {
      target: 'amil-expense.add-item',
      placement: 'bottom',
      title: 'Tambah Baris',
      body: 'Tambahkan satu baris per akun beban.',
    },
    {
      target: 'amil-expense.items',
      placement: 'top',
      title: 'Detail pengeluaran',
      body: 'Per baris, cari Akun Beban, isi Deskripsi, pilih Budget (kode anggaran), dan isi Jumlah. Ikon tong sampah menghapus baris bila ada lebih dari satu.',
    },
    {
      target: 'amil-expense.summary',
      placement: 'left',
      title: 'Ringkasan',
      body: 'Menampilkan Total Pengeluaran.',
    },
    {
      target: 'amil-expense.submit',
      placement: 'top',
      title: 'Simpan & Kirim Persetujuan',
      body: 'Aktif setelah ada minimal satu baris. Pengeluaran dikirim untuk otorisasi.',
    },
  ],
} satisfies GuideDef
