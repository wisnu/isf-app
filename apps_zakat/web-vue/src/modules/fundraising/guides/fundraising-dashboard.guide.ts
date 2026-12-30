import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'fundraising-dashboard',
  version: 1,
  title: 'Dashboard Penghimpunan',
  steps: [
    {
      title: 'Dashboard Penghimpunan',
      body: 'Halaman awal modul Penghimpunan: ringkasan jumlah data dan akses cepat ke menu yang boleh Anda buka.',
    },
    {
      target: 'fundraising-dashboard.kpi',
      placement: 'bottom',
      title: 'Kartu ringkasan',
      body: 'Setiap kartu menunjukkan jumlah data, misalnya Donatur Korporat, Donatur Individu, Konfirmasi Donasi (bulan berjalan), dan Bukti Setor Zakat. Kartu "Pending" menghitung pengajuan donatur yang menunggu persetujuan. Klik kartu untuk membuka menunya.',
    },
    {
      target: 'fundraising-dashboard.collection',
      placement: 'top',
      title: 'Dashboard penghimpunan',
      body: 'Berisi filter periode (bulan dan tahun) serta cabang, tombol Refresh, dan grafik/kartu penghimpunan. Hanya tampil bila Anda punya akses dashboard penghimpunan.',
      audience: { menu_key: 'dashboard.collection' },
    },
  ],
} satisfies GuideDef
