import type { GuideDef } from '@/shared/guide/types'

/** Aktivasi Cuti Kerja. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-leave-activation',
  version: 1,
  title: 'Aktivasi Cuti',
  menu_key: 'hr.leave.activation',
  steps: [
    {
      title: 'Aktifkan cuti yang disetujui',
      body: 'Halaman ini berisi pengajuan cuti yang sudah disetujui dan menunggu diaktifkan.',
    },
    {
      target: 'leave-activation.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut NIP atau nama, atau saring menurut jenis cuti, lalu tekan Tampilkan.',
    },
    {
      target: 'leave-activation.table',
      placement: 'top',
      title: 'Daftar menunggu aktivasi',
      body: 'Setiap baris menunjukkan karyawan, jenis, periode, dan jumlah hari kerja.',
    },
    {
      target: 'leave-activation.actions',
      placement: 'left',
      title: 'Aktifkan Cuti',
      body: 'Ikon mata membuka detail, ikon putar (Aktifkan) membuka konfirmasi. Aktivasi memotong plafond (kecuali Cuti Melahirkan dan izin Ibadah Umroh), membuat absensi hari kerja, dan tidak dapat dibatalkan. Peninjau pengajuan tidak bisa mengaktifkannya sendiri.',
      audience: { actions: ['detail', 'edit'] },
    },
  ],
} satisfies GuideDef
