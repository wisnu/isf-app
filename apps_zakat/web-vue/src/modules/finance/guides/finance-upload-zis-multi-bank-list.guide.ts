import type { GuideDef } from '@/shared/guide/types'

/** Daftar Upload ZIS Multi Bank. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-zis-multi-bank-list',
  version: 1,
  title: 'Daftar Upload ZIS Multi Bank',
  menu_key: 'finance.upload.zis_multi_bank_list',
  steps: [
    {
      title: 'Riwayat upload ZIS Multi Bank',
      body: 'Halaman ini menampilkan batch upload penerimaan ZIS multi bank. Data tidak dimuat otomatis: atur filter lalu klik Tampilkan.',
    },
    {
      target: 'upload-zis-multi-bank-list.filters',
      placement: 'bottom',
      title: 'Filter',
      body: 'Pilih rentang tanggal, atau cari nama file / keterangan, lalu klik Tampilkan.',
    },
    {
      target: 'upload-zis-multi-bank-list.status',
      placement: 'left',
      title: 'Arti status',
      body: 'Pending: menunggu otorisasi.\nDiproses: sedang diposting sistem.\nApproved: transaksi sudah terbentuk.\nGagal: proses gagal.',
    },
    {
      target: 'upload-zis-multi-bank-list.actions',
      placement: 'left',
      title: 'Lihat Detail / Hapus',
      body: 'Lihat Detail membuka isi batch. Hapus & Rollback Batch (bila Anda berhak) mengajukan penghapusan transaksi dan jurnalnya, dan baru berjalan setelah diotorisasi.',
    },
  ],
} satisfies GuideDef
