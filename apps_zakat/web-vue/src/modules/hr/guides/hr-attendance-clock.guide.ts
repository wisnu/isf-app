import type { GuideDef } from '@/shared/guide/types'

/** Absensi Harian (karyawan mencatat masuk/pulang sendiri). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-attendance-clock',
  version: 1,
  title: 'Absensi Harian',
  menu_key: 'hr.attendance.clock',
  steps: [
    {
      title: 'Catat kehadiran hari ini',
      body: 'Halaman ini dipakai untuk mencatat jam masuk dan jam pulang Anda sendiri pada hari ini.',
    },
    {
      target: 'clock.today',
      placement: 'bottom',
      title: 'Absensi hari ini',
      body: 'Menampilkan Status, jam Masuk, jam Pulang, dan Jam Kerja hari ini. Bila belum ada catatan, Status tertulis "Belum tercatat".',
    },
    {
      target: 'clock.actions',
      placement: 'top',
      title: 'Absen Masuk dan Absen Pulang',
      body: 'Tekan Absen Masuk saat tiba dan Absen Pulang saat selesai; Catatan boleh dikosongkan. Waktu dicatat otomatis oleh server, bukan dari perangkat Anda. Absen masuk hanya sekali per hari.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
