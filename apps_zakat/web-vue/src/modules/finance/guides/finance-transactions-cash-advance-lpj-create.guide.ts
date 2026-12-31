import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-cash-advance-lpj-create',
  version: 1,
  title: 'Input LPJ Uang Muka',
  menu_key: 'finance.transactions.cash_advance_lpj',
  steps: [
    {
      title: 'Mencatat LPJ uang muka',
      body: 'Halaman ini mencatat pertanggungjawaban uang muka karyawan. Pilih transaksi penyerahannya, tambahkan rincian penyaluran/amil, lalu kirim pengajuan.',
    },
    {
      target: 'cash-advance-lpj.reference',
      placement: 'right',
      title: 'Ref. transaksi penyerahan',
      body: 'Pilih Karyawan, lalu No. Transaksi Penyerahan yang belum di-LPJ. Tanggal, nilai, dan keterangan penyerahan terisi otomatis dan tidak bisa diubah.',
    },
    {
      target: 'cash-advance-lpj.return',
      placement: 'left',
      title: 'Transaksi pengembalian',
      body: 'Isi Tanggal dan Kas / Bank (wajib). Sumber Dana wajib bila ada item penyaluran. Nilai Dikembalikan dihitung otomatis: nilai penyerahan dikurangi total penyaluran; bila 0, kas tidak didebit.',
    },
    {
      target: 'cash-advance-lpj.items',
      placement: 'top',
      title: 'Rincian penyaluran / amil',
      body: 'Tabel ini memuat pemakaian uang muka. Ikon pensil mengoreksi baris, ikon tong sampah menghapusnya. Bila kosong, seluruh nilai penyerahan dikembalikan ke kas.',
    },
    {
      target: 'cash-advance-lpj.add-distribution',
      placement: 'bottom',
      title: 'Tambah Penyaluran',
      body: 'Menambah rincian penyaluran dana. Aktif setelah transaksi penyerahan dipilih; tidak bisa dipakai bila kas yang dipilih adalah kas amil.',
    },
    {
      target: 'cash-advance-lpj.add-amil',
      placement: 'bottom',
      title: 'Tambah Amil',
      body: 'Menambah rincian pemakaian untuk amil. Aktif setelah transaksi penyerahan dipilih.',
    },
    {
      target: 'cash-advance-lpj.submit',
      placement: 'top',
      title: 'Kirim Pengajuan',
      body: 'Mengirim LPJ untuk otorisasi. Tombol nonaktif bila ada peringatan merah, mis. nilai melebihi sisa uang muka.',
    },
  ],
} satisfies GuideDef
