import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-notification-email-sender',
  version: 1,
  title: 'Pengaturan Pengirim Email',
  menu_key: 'fundraising.email.sender-setting',
  steps: [
    {
      title: 'Pengirim Email',
      body: 'Halaman hanya-lihat. Kata sandi pengirim tidak ditampilkan dan tidak bisa diubah dari aplikasi ini; pengiriman email belum diaktifkan.',
    },
    {
      target: 'email-sender.address',
      placement: 'bottom',
      title: 'Alamat pengirim',
      body: 'Alamat email pengirim notifikasi, atau "Belum dikonfigurasi".',
    },
  ],
} satisfies GuideDef
