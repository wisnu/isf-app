import type { GuideDef } from '@/shared/guide/types'

/** Tinjauan Pengajuan Cuti. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-leave-review',
  version: 1,
  title: 'Tinjauan Pengajuan Cuti',
  menu_key: 'hr.leave.review',
  steps: [
    {
      title: 'Tinjau pengajuan cuti',
      body: 'Halaman ini berisi pengajuan cuti karyawan yang menunggu tinjauan. Anda dapat melihat detail, menyetujui, atau menolak.',
    },
    {
      target: 'leave-review.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut NIP atau nama, atau saring menurut jenis (Cuti Tahunan, Cuti Melahirkan, Izin). Tekan Tampilkan untuk menerapkan.',
    },
    {
      target: 'leave-review.table',
      placement: 'top',
      title: 'Daftar pengajuan',
      body: 'Setiap baris menunjukkan jenis, tanggal pengajuan, periode, dan jumlah hari.',
    },
    {
      target: 'leave-review.actions',
      placement: 'left',
      title: 'Detail, Setujui, Tolak',
      body: 'Ikon mata membuka detail, centang hijau menyetujui, dan tanda silang menolak dengan alasan wajib. Pengajuan yang disetujui berlanjut ke Aktivasi Cuti Kerja. Anda tidak bisa memutuskan pengajuan sendiri.',
      audience: { actions: ['detail', 'edit'] },
    },
  ],
} satisfies GuideDef
