import type { GuideDef } from '@/shared/guide/types'

/** Slip & Riwayat Penggajian (daftar). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-payroll-slips',
  version: 1,
  title: 'Slip & Riwayat Penggajian',
  menu_key: 'hr.payroll.slips',
  steps: [
    {
      title: 'Riwayat slip gaji',
      body: 'Halaman ini menampilkan slip gaji dan riwayat penggajian karyawan per periode.',
    },
    {
      target: 'slip-list.filters',
      placement: 'bottom',
      title: 'Cari dan saring',
      body: 'Cari menurut NIP atau nama, lalu saring menurut Bulan dan Tahun. Pengguna dengan akses beberapa cabang juga bisa memilih Cabang.',
    },
    {
      target: 'slip-list.table',
      placement: 'top',
      title: 'Daftar slip',
      body: 'Setiap baris menunjukkan periode, rencana gaji, Gaji Bersih, dan tanggal diterima. Ikon mata membuka rincian slip.',
      audience: { actions: ['detail'] },
    },
    {
      target: 'slip-list.add',
      placement: 'left',
      title: 'Buat Slip Gaji',
      body: 'Membuka formulir untuk membuat slip gaji baru bagi seorang karyawan.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
