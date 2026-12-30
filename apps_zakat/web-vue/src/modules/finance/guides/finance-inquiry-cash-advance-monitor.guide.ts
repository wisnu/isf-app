import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-inquiry-cash-advance-monitor',
  version: 1,
  title: 'Monitoring Uang Muka',
  menu_key: 'finance.inquiry.cash_advance_monitor',
  steps: [
    {
      title: 'Uang muka belum di-LPJ',
      body: 'Halaman ini menampilkan uang muka yang sudah diserahkan tetapi belum di-LPJ, dikelompokkan menurut umur sejak tanggal penyerahan. Data dimuat otomatis.',
    },
    {
      target: 'cash-advance-monitor.branch',
      placement: 'bottom',
      title: 'Cabang',
      body: 'Pengguna dengan akses semua cabang dapat memilih cabang. Pengguna lain melihat cabangnya sendiri.',
    },
    {
      target: 'cash-advance-monitor.refresh',
      placement: 'bottom',
      title: 'Muat ulang',
      body: 'Mengambil data terbaru.',
    },
    {
      target: 'cash-advance-monitor.follow-up',
      placement: 'bottom',
      title: 'Perlu ditindaklanjuti',
      body: 'Uang muka yang umurnya lebih dari 30 hari, beserta jumlah UM dan karyawannya. Total outstanding ada di bagian bawah kartu.',
    },
    {
      target: 'cash-advance-monitor.aging',
      placement: 'bottom',
      title: 'Komposisi umur',
      body: 'Membagi uang muka menurut umur: nominal, jumlah UM, dan persentasenya.',
    },
    {
      target: 'cash-advance-monitor.tabs',
      placement: 'bottom',
      title: 'Saring umur',
      body: 'Pilih Semua, > 30 hari, 0–30, 31–60, atau > 60 untuk menyaring daftar di bawahnya.',
    },
    {
      target: 'cash-advance-monitor.employee',
      placement: 'top',
      title: 'Per karyawan',
      body: 'Setiap kelompok adalah satu karyawan, berisi kartu uang muka dengan nomor transaksi, umur (hari), tanggal, dan nominal.',
    },
  ],
} satisfies GuideDef
