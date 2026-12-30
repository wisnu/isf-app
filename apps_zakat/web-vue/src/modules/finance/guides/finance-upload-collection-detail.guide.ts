import type { GuideDef } from '@/shared/guide/types'

/** Detail batch Upload Penghimpunan. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-collection-detail',
  version: 1,
  title: 'Detail Batch Upload Penghimpunan',
  menu_key: 'finance.upload.collection.approve',
  steps: [
    {
      title: 'Rincian satu batch',
      body: 'Halaman ini menampilkan isi batch upload penghimpunan dan status otorisasinya.',
    },
    {
      target: 'upload-collection-detail.info',
      placement: 'bottom',
      title: 'Informasi batch',
      body: 'Nama file, tanggal dan pengunggah, cabang, jumlah record, total nominal, serta status (Pending atau Approved).',
    },
    {
      target: 'upload-collection-detail.approve',
      placement: 'bottom',
      title: 'Otorisasi Batch',
      body: 'Tombol ini hanya tampil untuk batch berstatus Pending bagi yang berhak mengotorisasi. Setelah dikonfirmasi, semua transaksi dibuat dan dijurnal, dan tindakan ini tidak bisa dibatalkan.',
    },
    {
      target: 'upload-collection-detail.items',
      placement: 'top',
      title: 'Isi batch',
      body: 'Satu baris per transaksi: rekening, tanggal, keterangan, total, dan status. Kolom No Transaksi terisi setelah batch diotorisasi.',
    },
  ],
} satisfies GuideDef
