import type { GuideDef } from '@/shared/guide/types'

/** Laporan — Piutang Realisasi Penyaluran. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-receivable-realization',
  version: 1,
  title: 'Piutang Realisasi Penyaluran',
  menu_key: 'finance.reports.receivable_realization',
  steps: [
    {
      title: 'Piutang Realisasi Penyaluran',
      body: 'Laporan ini menampilkan piutang realisasi penyaluran. Outstanding adalah nilai realisasi dikurangi yang sudah dilaporkan (LPJ).',
    },
    {
      target: 'report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Pilih Cabang, Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'report.branch',
      placement: 'bottom',
      title: 'Cabang',
      body: 'Pilih cabang. Pengguna dengan akses semua cabang bisa memilih "Konsolidasi (Semua Cabang)"; pengguna lain terkunci pada cabangnya sendiri dan pilihan ini tidak bisa diubah.',
    },
    {
      target: 'report.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Laporan tidak tampil otomatis. Atur filter, lalu klik Tampilkan untuk memuat data. Mengubah filter mengosongkan hasil, jadi klik Tampilkan lagi.',
    },
    {
      target: 'report.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Mengunduh hasil laporan ke file Excel dengan filter yang sedang dipakai. Tombol aktif setelah laporan tampil dan ada datanya.',
    },
    {
      target: 'report.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Per memo: Tanggal, No. Memo, Jenis, Keterangan, Realisasi, Dilaporkan dan Outstanding, dengan baris TOTAL. Outstanding yang masih lebih dari nol berwarna kuning.',
    },
  ],
} satisfies GuideDef
