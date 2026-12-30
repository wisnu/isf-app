import type { GuideDef } from '@/shared/guide/types'

/** Upload ZIS Non Rutin (mutasi bank). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-zis-non-routine',
  version: 1,
  title: 'Upload ZIS Non Rutin',
  menu_key: 'finance.upload.zis_non_routine',
  steps: [
    {
      title: 'Unggah mutasi bank ZIS non rutin',
      body: 'Halaman ini mengunggah mutasi rekening bank (Mandiri / BSI) untuk penerimaan ZIS non rutin. Urutannya: pilih rekening, pilih file, isi Keterangan, baca file, lalu proses transaksi.',
    },
    {
      target: 'upload-zis-non-routine.bank',
      placement: 'bottom',
      title: 'Rekening Bank (wajib)',
      body: 'Pilih rekening lebih dulu. Nama Produk Default dan Nama Donatur Default terisi otomatis dari rekening itu, dan area file baru aktif setelah rekening dipilih.',
    },
    {
      target: 'upload-zis-non-routine.file',
      placement: 'bottom',
      title: 'Pilih file mutasi',
      body: 'Klik atau seret file mutasi rekening koran dari bank yang dipilih. Format file yang diterima tertera di area ini.',
    },
    {
      target: 'upload-zis-non-routine.description',
      placement: 'top',
      title: 'Keterangan (wajib)',
      body: 'Isi keterangan batch, mis. penerimaan ZIS non rutin bulan terkait. Tanpa keterangan, transaksi tidak bisa diproses.',
    },
    {
      target: 'upload-zis-non-routine.parse',
      placement: 'bottom',
      title: 'Proses Baca File',
      body: 'Menampilkan rincian dan hasil validasi tanpa menyimpan. Bila ada baris invalid, perbaiki file lalu baca ulang.',
    },
    {
      target: 'upload-zis-non-routine.submit',
      placement: 'top',
      title: 'Proses Transaksi',
      body: 'Aktif bila tidak ada baris invalid dan Keterangan terisi. Data disimpan melalui otorisasi: langsung terotorisasi bila dalam limit, selain itu menunggu supervisor.',
    },
  ],
} satisfies GuideDef
