import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-amil-income-create',
  version: 1,
  title: 'Input Penerimaan Amil',
  menu_key: 'finance.transactions.amil_income',
  steps: [
    {
      title: 'Mencatat penerimaan amil',
      body: 'Halaman ini mencatat penerimaan dana amil: isi header, tambahkan baris akun pendapatan, lalu Simpan & Submit.',
    },
    {
      target: 'amil-income.header',
      placement: 'right',
      title: 'Header penerimaan',
      body: 'Isi Tanggal Transaksi dan Jenis Pembayaran (Bank, Kas Cabang, atau Kas Kecil). Pengguna dengan akses lintas cabang juga memilih Cabang. Penerima otomatis terisi username Anda.',
    },
    {
      target: 'amil-income.account',
      placement: 'right',
      title: 'Rekening Tujuan',
      body: 'Wajib dipilih; daftar rekening menyesuaikan Jenis Pembayaran.',
    },
    {
      target: 'amil-income.add-item',
      placement: 'bottom',
      title: 'Tambah Baris',
      body: 'Tambahkan satu baris per akun pendapatan.',
    },
    {
      target: 'amil-income.items',
      placement: 'top',
      title: 'Detail penerimaan',
      body: 'Per baris, cari Akun Pendapatan, isi Deskripsi (opsional) dan Jumlah. Ikon tong sampah menghapus baris bila ada lebih dari satu.',
    },
    {
      target: 'amil-income.summary',
      placement: 'left',
      title: 'Ringkasan',
      body: 'Menampilkan Total Penerimaan.',
    },
    {
      target: 'amil-income.submit',
      placement: 'top',
      title: 'Simpan & Submit',
      body: 'Aktif setelah ada minimal satu baris. Penerimaan dikirim untuk otorisasi.',
    },
  ],
} satisfies GuideDef
