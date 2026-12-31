import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-report-outgoing-document',
  version: 1,
  title: 'Laporan Dokumen Keluar',
  menu_key: 'generalaffair.report.outgoing-document',
  steps: [
    {
      title: 'Laporan Dokumen Keluar',
      body: 'Laporan dokumen yang dikirim keluar dari organisasi. Data laporan tidak dimuat otomatis: atur filter lalu klik Tampilkan.',
    },
    {
      target: 'outgoing-doc-report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Tanggal Dari dan Tanggal Sampai wajib diisi. Jenis Dokumen boleh dikosongkan untuk semua jenis.',
    },
    {
      target: 'outgoing-doc-report.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Memuat laporan sesuai filter. Kolom: Jenis Dokumen, No Dokumen, Tujuan, Perihal, Tgl Dokumen, Tgl Kirim, Keterangan.',
    },
    {
      target: 'outgoing-doc-report.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Aktif setelah laporan ditampilkan. Mengunduh hasil laporan ke file Excel.',
    },
    {
      target: 'outgoing-doc-report.empty',
      placement: 'top',
      title: 'Area laporan',
      body: 'Sebelum Tampilkan, area ini kosong. Setelahnya berisi jumlah dokumen dan tabel laporan.',
    },
  ],
} satisfies GuideDef
