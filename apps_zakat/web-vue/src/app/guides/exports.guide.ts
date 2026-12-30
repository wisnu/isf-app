import type { GuideDef } from '@/shared/guide/types'

/** Unduhan — daftar export laporan besar milik user sendiri. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'exports',
  version: 1,
  title: 'Unduhan',
  steps: [
    {
      title: 'Export laporan besar',
      body: 'Export laporan yang besar diproses di belakang layar, jadi Anda tidak perlu menunggu di halaman laporan. Hasilnya muncul di daftar ini.',
    },
    {
      target: 'exports.list',
      placement: 'top',
      title: 'Status dan unduh',
      body: 'Setiap baris menampilkan status: Menunggu, Diproses, Siap, Gagal, atau Kedaluwarsa. Bila statusnya Siap, klik ikon unduh untuk menyimpan file. Bila Gagal, alasannya tampil di bawah judul.',
    },
    {
      target: 'exports.list',
      placement: 'top',
      title: 'Batalkan atau hapus',
      body: 'Ikon tempat sampah membatalkan export yang masih berjalan, atau menghapus export yang sudah selesai. File hanya tersimpan beberapa jam (sesuai keterangan di bagian atas halaman), lalu kedaluwarsa.',
    },
    {
      target: 'exports.refresh',
      placement: 'bottom',
      title: 'Segarkan',
      body: 'Ambil status terbaru bila export yang Anda tunggu belum berubah.',
    },
  ],
} satisfies GuideDef
