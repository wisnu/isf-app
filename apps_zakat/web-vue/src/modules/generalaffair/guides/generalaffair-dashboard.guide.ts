import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-dashboard',
  version: 1,
  title: 'Dashboard Administrasi & Umum',
  steps: [
    {
      title: 'Halaman awal modul Administrasi & Umum',
      body: 'Menampilkan ringkasan jumlah data dan akses cepat ke menu yang paling sering Anda pakai. Kartu hanya muncul untuk menu yang Anda punya aksesnya.',
    },
    {
      title: 'Kartu ringkasan',
      body: 'Tiap kartu menampilkan jumlah data: Dokumen Masuk, Dokumen Keluar, Aset Tetap, Aset Pending (menunggu otorisasi), dan Item ATK. Klik kartu untuk membuka daftarnya.',
    },
    {
      title: 'Menu Favorit',
      body: 'Menu yang Anda tandai dengan bintang di sidebar tampil di sini sebagai pintasan. Klik bintang pada pintasan untuk menghapusnya dari favorit.',
    },
  ],
} satisfies GuideDef
