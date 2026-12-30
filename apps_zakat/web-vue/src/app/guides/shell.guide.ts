import type { GuideDef } from '@/shared/guide/types'

/** Tur pengenalan kerangka aplikasi (semua user). Langkah yang elemennya tidak tampil di layar ini dilewati. */
export default {
  id: 'shell',
  version: 1,
  title: 'Tur Pengenalan',
  steps: [
    {
      title: 'Selamat datang',
      body: 'Tur singkat ini menunjukkan cara berpindah modul, mencari menu, dan membuka panduan di setiap halaman. Gunakan tombol Lanjut, atau tombol panah kiri/kanan di keyboard.',
    },
    {
      target: 'shell.domain-rail',
      placement: 'right',
      title: 'Pilih modul',
      body: 'Kolom paling kiri berisi modul aplikasi (mis. Keuangan atau Program / Penyaluran). Klik ikon modul untuk menampilkan menunya di sebelahnya.',
    },
    {
      target: 'shell.menu-search',
      placement: 'right',
      title: 'Cari menu',
      body: 'Ketik nama menu atau fitur, mis. "penghimpunan" atau "jurnal", untuk langsung menemukannya.',
    },
    {
      target: 'shell.favorites',
      placement: 'right',
      title: 'Menu favorit',
      body: 'Tandai menu yang sering dipakai dengan ikon bintang di samping namanya. Menu tersebut dikumpulkan di tab ⭐ Favorit.',
    },
    {
      target: 'shell.menu-toggle',
      title: 'Buka/tutup menu',
      body: 'Sembunyikan menu samping agar area kerja lebih lebar. Di HP, tombol ini membuka daftar menu.',
    },
    {
      target: 'shell.bottom-nav',
      placement: 'top',
      title: 'Navigasi cepat',
      body: 'Di HP, Beranda, Otorisasi, Menu, dan Profil ada di bagian bawah layar. Tombol Menu membuka daftar menu lengkap.',
      only: 'mobile',
    },
    {
      target: 'shell.exports',
      title: 'Unduhan',
      body: 'File ekspor laporan yang diproses di latar belakang muncul di sini. Angka merah = file siap diunduh.',
    },
    {
      target: 'shell.help',
      title: 'Bantuan di setiap halaman',
      body: 'Klik tanda tanya ini untuk membuka tur halaman yang sedang dibuka atau mengulang tur ini. Titik biru berarti ada panduan baru untuk halaman ini.\n\nCari juga ikon ⓘ di samping isian formulir untuk penjelasan singkat.',
    },
    {
      target: 'shell.user-menu',
      placement: 'bottom',
      title: 'Akun Anda',
      body: 'Ubah password, atur perangkat & keamanan, notifikasi, atau keluar dari aplikasi.',
    },
  ],
} satisfies GuideDef
