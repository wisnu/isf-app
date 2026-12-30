import type { GuideDef } from '@/shared/guide/types'

/** Administrasi & Umum — Dashboard modul. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'generalaffair-dashboard',
  version: 1,
  title: 'Dashboard Administrasi & Umum',
  steps: [
    {
      title: 'Halaman awal modul Administrasi & Umum',
      body: 'Menampilkan ringkasan jumlah data dan pintasan ke menu favorit Anda. Isinya mengikuti hak akses menu Anda.',
    },
    {
      target: 'generalaffair-dashboard.kpis',
      placement: 'bottom',
      title: 'Kartu ringkasan',
      body: 'Kartu menampilkan jumlah Dokumen Masuk, Dokumen Keluar, Aset Tetap, Aset Pending (menunggu otorisasi), dan Item ATK. Klik kartu untuk membuka daftarnya.',
    },
    {
      title: 'Akses Favorit',
      body: 'Menu yang Anda tandai bintang di sidebar tampil di bagian bawah sebagai pintasan. Klik bintang pada pintasan untuk menghapusnya dari favorit.',
    },
  ],
} satisfies GuideDef
