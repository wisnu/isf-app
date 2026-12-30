import type { GuideDef } from '@/shared/guide/types'

/** Upload ZIS Multi Bank. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-zis-multi-bank',
  version: 1,
  title: 'Upload ZIS Multi Bank',
  menu_key: 'finance.upload.zis_multi_bank',
  steps: [
    {
      title: 'Unggah mutasi beberapa rekening bank',
      body: 'Halaman ini mengunggah penerimaan ZIS dari mutasi beberapa rekening bank dalam satu file Excel. Urutannya: siapkan file dari Template, isi Keterangan Batch, baca file, perbaiki baris invalid, lalu kirim ke otorisasi.',
    },
    {
      target: 'upload-zis-multi-bank.template',
      placement: 'bottom',
      title: 'Unduh template',
      body: 'Unduh format Excel yang dipakai, lalu isi dengan data mutasi.',
    },
    {
      target: 'upload-zis-multi-bank.file',
      placement: 'bottom',
      title: 'Pilih file Excel',
      body: 'Klik atau seret file .xls / .xlsx. Tanggal memakai format DD/MM/YYYY, dan TotalKredit harus sama dengan jumlah 14 kolom produk.',
    },
    {
      target: 'upload-zis-multi-bank.description',
      placement: 'top',
      title: 'Keterangan Batch (wajib)',
      body: 'Isi keterangan yang menjelaskan batch ini, mis. periode mutasi. Tanpa keterangan, batch tidak bisa dikirim.',
    },
    {
      target: 'upload-zis-multi-bank.parse',
      placement: 'bottom',
      title: 'Proses Baca File',
      body: 'Menampilkan rincian dan hasil validasi per baris tanpa menyimpan. Bila ada baris invalid, perbaiki file lalu baca ulang.',
    },
    {
      target: 'upload-zis-multi-bank.submit',
      placement: 'top',
      title: 'Simpan & Kirim ke Otorisasi',
      body: 'Aktif bila tidak ada baris invalid dan Keterangan terisi. Pesan di sebelah kirinya menjelaskan bila tombol belum bisa dipakai.',
    },
  ],
} satisfies GuideDef
