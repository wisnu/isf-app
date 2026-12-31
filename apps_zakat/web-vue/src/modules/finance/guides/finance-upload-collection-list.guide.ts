import type { GuideDef } from '@/shared/guide/types'

/** Daftar / otorisasi batch Upload Penghimpunan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-collection-list',
  version: 1,
  title: 'Otorisasi Upload',
  menu_key: 'finance.upload.collection.approve',
  steps: [
    {
      title: 'Daftar batch upload penghimpunan',
      body: 'Halaman ini berisi batch upload penghimpunan yang menunggu atau sudah diotorisasi. Klik satu batch untuk membuka detail dan otorisasinya.',
    },
    {
      target: 'upload-collection-list.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Pilih rentang tanggal Dari dan Sampai, serta Status (Semua, Pending, atau Approved).',
    },
    {
      target: 'upload-collection-list.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Daftar tidak dimuat otomatis. Klik Tampilkan setelah filter diatur.',
    },
    {
      target: 'upload-collection-list.status',
      placement: 'left',
      title: 'Arti status',
      body: 'Pending: menunggu otorisasi.\nDiproses: sudah disetujui dan sedang diposting sistem. Daftar diperbarui otomatis tiap 5 detik.\nApproved: transaksi sudah terbentuk.\nGagal: proses gagal.',
    },
    {
      target: 'upload-collection-list.table',
      placement: 'top',
      title: 'Buka detail batch',
      body: 'Klik baris batch untuk melihat isi dan, bila Anda berhak, mengotorisasinya.',
    },
  ],
} satisfies GuideDef
