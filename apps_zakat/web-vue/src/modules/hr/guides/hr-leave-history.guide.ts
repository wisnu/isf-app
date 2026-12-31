import type { GuideDef } from '@/shared/guide/types'

/** Riwayat Cuti Kerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-leave-history',
  version: 1,
  title: 'Riwayat Cuti',
  menu_key: 'hr.leave.history',
  steps: [
    {
      title: 'Riwayat cuti karyawan',
      body: 'Halaman ini menampilkan pengajuan cuti yang sudah diaktivasi atau ditolak. Hanya untuk dilihat, tidak ada yang diubah di sini.',
    },
    {
      target: 'leave-history.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut NIP atau nama, atau saring menurut jenis (Cuti Tahunan, Cuti Melahirkan, Izin), lalu tekan Tampilkan.',
    },
    {
      target: 'leave-history.table',
      placement: 'top',
      title: 'Daftar riwayat',
      body: 'Setiap baris menunjukkan tanggal pengajuan, periode, dan jumlah hari. Ikon mata membuka detail pengajuan.',
    },
    {
      target: 'leave-history.status',
      placement: 'bottom',
      title: 'Status',
      body: 'Diaktivasi (hijau): cuti sudah berlaku.\nDitolak (merah): pengajuan tidak disetujui.',
    },
  ],
} satisfies GuideDef
