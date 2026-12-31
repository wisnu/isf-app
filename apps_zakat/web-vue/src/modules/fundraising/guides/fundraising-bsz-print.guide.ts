import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-bsz-print',
  version: 1,
  title: 'Cetak Bukti Setor Zakat',
  menu_key: 'fundraising.donation.bsz',
  steps: [
    {
      title: 'Cetak BSZ',
      body: 'Tampilan Bukti Setor Zakat siap cetak.',
    },
    {
      target: 'bsz-print.document',
      placement: 'top',
      title: 'Isi BSZ',
      body: 'Nomor dan tanggal BSZ, data muzakki, serta rincian objek zakat.',
    },
    {
      target: 'bsz-print.print',
      placement: 'bottom',
      title: 'Cetak BSZ',
      body: 'Klik untuk mencetak halaman ini. Kembali ke Daftar membawa Anda ke daftar BSZ.',
    },
  ],
} satisfies GuideDef
