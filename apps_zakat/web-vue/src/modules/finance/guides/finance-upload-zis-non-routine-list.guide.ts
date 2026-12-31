import type { GuideDef } from '@/shared/guide/types'

/** Daftar Upload ZIS Non Rutin. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-zis-non-routine-list',
  version: 1,
  title: 'Daftar Upload ZIS Non Rutin',
  menu_key: 'finance.upload.zis_non_routine_list',
  steps: [
    {
      title: 'Riwayat upload ZIS Non Rutin',
      body: 'Halaman ini menampilkan batch upload mutasi bank ZIS non rutin. Data tidak dimuat otomatis: atur filter lalu klik Tampilkan.',
    },
    {
      target: 'upload-zis-non-routine-list.filters',
      placement: 'bottom',
      title: 'Filter',
      body: 'Pilih rentang tanggal, atau cari nama file / keterangan, lalu klik Tampilkan.',
    },
    {
      target: 'upload-zis-non-routine-list.status',
      placement: 'left',
      title: 'Arti status',
      body: 'Pending: menunggu otorisasi.\nDiproses: sedang diposting sistem.\nApproved: transaksi sudah terbentuk.\nGagal: proses gagal.',
    },
    {
      target: 'upload-zis-non-routine-list.actions',
      placement: 'left',
      title: 'Lihat Detail / Hapus',
      body: 'Lihat Detail membuka isi batch. Hapus & Rollback Batch (bila Anda berhak) mengajukan penghapusan transaksi dan jurnalnya, dan baru berjalan setelah diotorisasi.',
    },
  ],
} satisfies GuideDef
