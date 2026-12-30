import type { GuideDef } from '@/shared/guide/types'

/** Laporan — Laporan Realisasi Project (Memo). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-memo-realization',
  version: 1,
  title: 'Laporan Realisasi Project (Memo)',
  menu_key: 'finance.reports.memo_realization',
  steps: [
    {
      title: 'Laporan Realisasi Project (Memo)',
      body: 'Laporan ini meringkas realisasi per memo distribusi, termasuk outstanding (nilai memo dikurangi realisasi).',
    },
    {
      target: 'report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Pilih Cabang, ketik No/Subjek Memo bila ingin mencari memo tertentu, lalu isi Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'report.branch',
      placement: 'bottom',
      title: 'Cabang',
      body: 'Pilih cabang. Pengguna dengan akses semua cabang bisa memilih "Konsolidasi (Semua Cabang)"; pengguna lain terkunci pada cabangnya sendiri dan pilihan ini tidak bisa diubah.',
    },
    {
      target: 'report.memo-search',
      placement: 'bottom',
      title: 'Cari memo',
      body: 'Opsional. Ketik sebagian nomor atau subjek memo (mis. DPNY atau nama kegiatan) untuk mempersempit hasil.',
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
      body: 'Per memo: Tanggal, No. Memo, Subjek, Nilai Memo, Realisasi, Pengembalian dan Outstanding.',
    },
  ],
} satisfies GuideDef
