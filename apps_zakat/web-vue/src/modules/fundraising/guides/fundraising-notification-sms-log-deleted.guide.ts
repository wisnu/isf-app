import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-notification-sms-log-deleted',
  version: 1,
  title: 'SMS Log Dihapus',
  menu_key: 'fundraising.sms.log-deleted',
  steps: [
    {
      title: 'SMS Log Dihapus',
      body: 'Arsip log SMS yang dihapus (hanya lihat). Data tidak dimuat otomatis.',
    },
    {
      target: 'sms-log.filters',
      placement: 'bottom',
      title: 'Filter',
      body: 'Isi Tanggal Awal dan Tanggal Akhir (awalnya hari ini), dan bila perlu pilih Jenis SMS.',
    },
    {
      target: 'sms-log.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Klik untuk memuat log pada rentang tanggal.',
    },
    {
      target: 'sms-log.pagination',
      placement: 'bottom',
      title: 'Paginasi',
      body: 'Tombol halaman dan jumlah catatan ada di atas tabel.',
    },
    {
      target: 'sms-log.table',
      placement: 'top',
      title: 'Hasil',
      body: 'Tanggal, donatur, telepon, jenis, dan pesan, serta siapa yang menghapus dan kapan.',
    },
  ],
} satisfies GuideDef
