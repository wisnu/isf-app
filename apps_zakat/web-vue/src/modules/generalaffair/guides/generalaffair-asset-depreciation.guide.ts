import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-asset-depreciation',
  version: 1,
  title: 'Proses Depresiasi Asset',
  menu_key: 'generalaffair.asset.depreciation',
  steps: [
    {
      title: 'Penyusutan aset per tahun',
      body: 'Hitung dulu jadwal penyusutan yang jatuh tempo, periksa hasilnya, lalu ajukan prosesnya. Jurnal baru diposting setelah disetujui SPVGA.',
    },
    {
      target: 'asset-depreciation.tabs',
      placement: 'bottom',
      title: 'Kalkulasi & Proses / Riwayat Proses',
      body: 'Tab pertama untuk menghitung dan mengajukan. Tab Riwayat Proses menampilkan proses depresiasi yang sudah dilakukan.',
    },
    {
      target: 'asset-depreciation.filters',
      placement: 'bottom',
      title: 'Pilih tahun lalu Tampilkan Kalkulasi',
      body: 'Pilih Tahun Proses (dan Cabang bila Anda punya akses semua cabang), lalu klik Tampilkan Kalkulasi. Data tidak dihitung otomatis.',
    },
    {
      target: 'asset-depreciation.summary',
      placement: 'bottom',
      title: 'Ringkasan hasil kalkulasi',
      body: 'Menampilkan Total Aset, Total Transaksi (Aset-Bulan) dan Total Nilai Penyusutan. Rincian per aset ada di tabel di bawahnya.',
    },
    {
      target: 'asset-depreciation.process',
      placement: 'bottom',
      title: 'Proses Depresiasi',
      body: 'Aktif setelah ada hasil kalkulasi. Klik lalu konfirmasi dengan Ajukan Otorisasi; pengajuan masuk antrean otorisasi SPVGA.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
