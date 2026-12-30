import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-receivable-external-debtors',
  version: 1,
  title: 'Daftar Debitur Non Karyawan',
  menu_key: 'finance.receivable.external_debtors',
  steps: [
    {
      title: 'Debitur non karyawan',
      body: 'Halaman ini menampilkan daftar debitur non karyawan: kode, nama, telepon, alamat, keterangan, dan cabang.',
    },
    {
      target: 'external-debtor.search',
      placement: 'bottom',
      title: 'Cari debitur',
      body: 'Ketik kode atau nama debitur, lalu tekan Enter atau klik Tampilkan.',
    },
    {
      target: 'external-debtor.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Memuat ulang daftar sesuai kata kunci pencarian.',
    },
    {
      target: 'external-debtor.table',
      placement: 'top',
      title: 'Daftar debitur',
      body: 'Gunakan paginasi di atas tabel untuk berpindah halaman atau mengubah jumlah baris.',
    },
  ],
} satisfies GuideDef
