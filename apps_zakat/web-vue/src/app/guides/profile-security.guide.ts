import type { GuideDef } from '@/shared/guide/types'

/** Keamanan & Perangkat — passkey dan sesi login. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'profile-security',
  version: 1,
  title: 'Keamanan & Perangkat',
  steps: [
    {
      title: 'Keamanan akun',
      body: 'Di halaman ini Anda mengelola passkey (cara masuk tanpa mengetik password) dan melihat perangkat mana saja yang sedang login ke akun Anda.',
    },
    {
      target: 'security.passkey',
      placement: 'bottom',
      title: 'Passkey',
      body: 'Passkey memungkinkan masuk dengan sidik jari, wajah, atau PIN perangkat. Klik Tambah passkey untuk mendaftarkan perangkat ini; tombol Hapus melepas passkey yang tidak dipakai. Tombol Tambah nonaktif bila layanan passkey belum tersedia atau perangkat tidak mendukung.',
    },
    {
      target: 'security.devices',
      placement: 'top',
      title: 'Perangkat yang login',
      body: 'Daftar sesi aktif beserta metode masuk dan waktu terakhir aktif. Perangkat yang sedang Anda pakai ditandai "Perangkat ini". Klik Keluarkan untuk mengeluarkan satu perangkat.',
    },
    {
      target: 'security.revoke-others',
      placement: 'bottom',
      title: 'Keluarkan semua perangkat lain',
      body: 'Gunakan bila Anda lupa logout di komputer lain atau kehilangan perangkat. Semua perangkat selain yang Anda pakai akan keluar, dan notifikasi otorisasinya dinonaktifkan. Tombol ini nonaktif bila tidak ada perangkat lain.',
    },
  ],
} satisfies GuideDef
