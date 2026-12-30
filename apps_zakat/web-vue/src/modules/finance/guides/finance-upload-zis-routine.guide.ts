import type { GuideDef } from '@/shared/guide/types'

/** Upload ZIS Rutin (potongan ZIS pegawai / Human Capital). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-upload-zis-routine',
  version: 1,
  title: 'Upload ZIS Rutin',
  menu_key: 'finance.upload.zis_routine',
  steps: [
    {
      title: 'Unggah potongan ZIS rutin',
      body: 'Halaman ini mengunggah penghimpunan dana rutin (potongan ZIS pegawai / Human Capital) dari file Excel. Urutannya: pilih file dan tanggal transaksi, baca file, periksa pratinjau, lalu kirim ke otorisasi.',
    },
    {
      target: 'upload-zis-routine.file',
      placement: 'bottom',
      title: 'Pilih file Excel',
      body: 'Klik atau seret file .xls / .xlsx ke area ini. Sistem membaca periode dari sel A2 dan data mulai baris 8.',
    },
    {
      target: 'upload-zis-routine.date',
      placement: 'bottom',
      title: 'Tanggal Transaksi',
      body: 'Tanggal yang dipakai untuk transaksi yang diposting. Bila diubah setelah file dibaca, nilai terbaru dipakai saat dikirim.',
    },
    {
      target: 'upload-zis-routine.parse',
      placement: 'bottom',
      title: 'Proses Baca File',
      body: 'Menampilkan pratinjau tanpa menyimpan apa pun. Bila periode yang sama pernah diupload atau masih menunggu otorisasi, muncul peringatan dan data tidak bisa dikirim.',
    },
    {
      target: 'upload-zis-routine.preview',
      placement: 'top',
      title: 'Periksa pratinjau',
      body: 'Cocokkan rincian dan total dengan sumber data sebelum mengirim.',
    },
    {
      target: 'upload-zis-routine.submit',
      placement: 'top',
      title: 'Simpan & Kirim ke Otorisasi',
      body: 'Data disimpan dan menunggu supervisor. Transaksi diposting setelah disetujui di menu Otorisasi.',
    },
  ],
} satisfies GuideDef
