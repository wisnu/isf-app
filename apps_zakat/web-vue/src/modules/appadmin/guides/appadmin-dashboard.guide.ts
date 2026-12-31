import type { GuideDef } from '@/shared/guide/types'

/** Pengaturan Akses — Dashboard modul. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'appadmin-dashboard',
  version: 1,
  title: 'Dashboard Pengaturan Akses',
  steps: [
    {
      title: 'Halaman awal Pengaturan Akses',
      body: 'Menampilkan ringkasan jumlah data dan pintasan ke menu favorit Anda. Isinya mengikuti hak akses menu Anda.',
    },
    {
      target: 'appadmin-dashboard.kpis',
      placement: 'bottom',
      title: 'Kartu ringkasan',
      body: 'Kartu menampilkan jumlah User, Role, dan Cabang. Klik kartu untuk membuka daftarnya.',
    },
    {
      title: 'Akses Favorit',
      body: 'Menu yang Anda tandai bintang di sidebar tampil di bagian bawah sebagai pintasan. Klik bintang pada pintasan untuk menghapusnya dari favorit.',
    },
  ],
} satisfies GuideDef
