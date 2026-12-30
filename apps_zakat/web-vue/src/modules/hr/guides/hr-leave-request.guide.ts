import type { GuideDef } from '@/shared/guide/types'

/** Pengajuan Cuti Kerja (karyawan). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-leave-request',
  version: 1,
  title: 'Pengajuan Cuti',
  menu_key: 'hr.leave.request',
  steps: [
    {
      title: 'Ajukan cuti atau izin',
      body: 'Halaman ini menampilkan saldo cuti Anda dan dipakai untuk mengajukan Cuti Tahunan, Cuti Melahirkan, atau Izin.',
    },
    {
      target: 'leave-request.balance',
      placement: 'bottom',
      title: 'Saldo Cuti Saya',
      body: 'Menampilkan Sisa Tahun Lalu, Sisa Tahun Ini, dan Total Saldo dalam hari. Bila plafond belum tersedia, hubungi HRD.',
    },
    {
      target: 'leave-request.types',
      placement: 'bottom',
      title: 'Pilih jenis',
      body: 'Pilih tab Cuti Tahunan, Cuti Melahirkan, atau Izin. Isian di bawahnya menyesuaikan jenis yang dipilih.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'leave-request.form',
      placement: 'top',
      title: 'Isi formulir',
      body: 'Isi Tanggal Pengajuan, Alamat Selama Cuti, Tanggal Mulai, dan Tanggal Selesai (wajib), lalu isian khusus jenis yang dipilih. Hanya hari kerja (Senin–Jumat) yang dihitung. Tanggal yang bertumpuk dengan pengajuan lain ditolak.',
      audience: { actions: ['tambah'] },
    },
    {
      target: 'leave-request.submit',
      placement: 'top',
      title: 'Ajukan Cuti',
      body: 'Pengajuan dikirim ke Tinjauan Pengajuan Cuti. Bila disetujui, cuti masih perlu diaktifkan di Aktivasi Cuti Kerja. Saldo baru dipotong saat aktivasi, kecuali Cuti Melahirkan dan izin Ibadah Umroh.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
