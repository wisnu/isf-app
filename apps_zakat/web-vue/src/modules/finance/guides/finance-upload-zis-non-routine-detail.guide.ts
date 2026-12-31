import type { GuideDef } from '@/shared/guide/types'

/** Detail batch Upload ZIS Non Rutin. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-zis-non-routine-detail',
  version: 1,
  title: 'Detail Batch Upload ZIS Non Rutin',
  menu_key: 'finance.upload.zis_non_routine_list',
  steps: [
    {
      title: 'Rincian satu batch',
      body: 'Halaman ini menampilkan isi satu batch upload ZIS Non Rutin. Gunakan Kembali untuk ke daftar.',
    },
    {
      target: 'upload-zis-non-routine-detail.info',
      placement: 'bottom',
      title: 'Informasi batch',
      body: 'Status batch di pojok kanan atas, lalu bank, rekening, nama file, tanggal dan pengunggah, yang menyetujui, keterangan, total data, dan total nominal.',
    },
    {
      target: 'upload-zis-non-routine-detail.items',
      placement: 'top',
      title: 'Isi batch',
      body: 'Satu baris per transaksi hasil baca file mutasi, lengkap dengan nominalnya.',
    },
    {
      target: 'upload-zis-non-routine-detail.delete',
      placement: 'bottom',
      title: 'Ajukan Hapus',
      body: 'Mengajukan penghapusan batch ini. Bila tombol nonaktif, arahkan kursor untuk melihat alasannya. Penghapusan baru berjalan setelah diotorisasi.',
    },
  ],
} satisfies GuideDef
