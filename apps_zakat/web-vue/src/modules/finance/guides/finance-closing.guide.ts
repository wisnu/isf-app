import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-closing',
  version: 1,
  title: 'Tutup Buku',
  menu_key: 'finance.closing',
  steps: [
    {
      title: 'Penutupan buku harian',
      body: 'Halaman ini menampilkan status Tutup Buku dan memungkinkan menutup buku harian atau membukanya kembali (BackDate). Keduanya diajukan lewat Otorisasi.',
    },
    {
      target: 'closing.status',
      placement: 'bottom',
      title: 'Status saat ini',
      body: 'Hari aktif, Tanggal tutup terakhir, dan Daily balance terakhir.',
    },
    {
      target: 'closing.close-day',
      placement: 'bottom',
      title: 'Tutup Buku',
      body: 'Mengajukan penutupan buku sampai tanggal yang dipilih (mulai hari aktif). Tombol nonaktif bila masih ada pengajuan yang berjalan; arahkan kursor ke tombol untuk melihat alasannya.',
      audience: { menu_key: 'finance.closing.close_day' },
    },
    {
      target: 'closing.backdate',
      placement: 'bottom',
      title: 'BackDate',
      body: 'Mengajukan pembukaan ulang buku ke tanggal sebelumnya. Alasan wajib diisi.',
      audience: { menu_key: 'finance.closing.backdate' },
    },
    {
      target: 'closing.refresh',
      placement: 'bottom',
      title: 'Refresh',
      body: 'Memuat ulang status dan riwayat.',
    },
    {
      target: 'closing.history',
      placement: 'top',
      title: 'Riwayat eksekusi',
      body: 'Daftar eksekusi Tutup Buku dan BackDate terakhir beserta pengaju, otorisator, dan statusnya.',
    },
  ],
} satisfies GuideDef
