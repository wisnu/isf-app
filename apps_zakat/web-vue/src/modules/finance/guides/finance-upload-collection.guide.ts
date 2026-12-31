import type { GuideDef } from '@/shared/guide/types'

/** Upload Penghimpunan (inputer). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-collection',
  version: 1,
  title: 'Upload Penghimpunan',
  menu_key: 'finance.upload.collection',
  steps: [
    {
      title: 'Unggah penghimpunan dari Excel',
      body: 'Halaman ini mencatat banyak penerimaan sekaligus dari satu file Excel. Urutannya: siapkan file dari Template, Parse File untuk melihat pratinjau, lalu Submit untuk Otorisasi.',
    },
    {
      target: 'upload-collection.template',
      placement: 'bottom',
      title: 'Unduh template',
      body: 'Klik Template untuk mengunduh format Excel yang dipakai. Isi data di file tersebut agar kolomnya terbaca.',
    },
    {
      target: 'upload-collection.file',
      placement: 'bottom',
      title: 'Pilih file',
      body: 'Pilih file Excel (.xls atau .xlsx) dari komputer Anda.',
    },
    {
      target: 'upload-collection.parse',
      placement: 'bottom',
      title: 'Parse File',
      body: 'Sistem membaca file dan menampilkan pratinjau per baris dengan status valid, warning, atau invalid beserta pesannya. Belum ada yang tersimpan pada tahap ini.',
    },
    {
      target: 'upload-collection.summary',
      placement: 'bottom',
      title: 'Ringkasan pratinjau',
      body: 'Menampilkan jumlah baris yang akan disimpan, jumlah baris invalid, dan total nominal. Baris invalid dilewati dan tidak ikut disimpan.',
    },
    {
      target: 'upload-collection.submit',
      placement: 'top',
      title: 'Submit untuk Otorisasi',
      body: 'Baris yang tidak invalid dikirim sebagai pengajuan. Transaksi baru terbentuk setelah supervisor mengotorisasinya. Pantau di Daftar Batch.',
    },
  ],
} satisfies GuideDef
