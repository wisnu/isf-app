import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'generalaffair-report-incoming-document',
  version: 1,
  title: 'Laporan Dokumen Masuk',
  menu_key: 'generalaffair.report.incoming-document',
  steps: [
    {
      title: 'Laporan Dokumen Masuk',
      body: 'Laporan dokumen yang masuk ke organisasi. Data laporan tidak dimuat otomatis: atur filter lalu klik Tampilkan.',
    },
    {
      target: 'incoming-doc-report.filters',
      placement: 'bottom',
      title: 'Filter laporan',
      body: 'Tanggal Dari dan Tanggal Sampai wajib diisi. Jenis Dokumen boleh dikosongkan untuk semua jenis.',
    },
    {
      target: 'incoming-doc-report.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Memuat laporan sesuai filter. Kolom: Jenis Dokumen, No Dokumen, Pengirim, Perihal, Tgl Dokumen, Tgl Terima, Keterangan.',
    },
    {
      target: 'incoming-doc-report.export',
      placement: 'bottom',
      title: 'Export Excel',
      body: 'Aktif setelah laporan ditampilkan. Mengunduh hasil laporan ke file Excel.',
    },
    {
      target: 'incoming-doc-report.empty',
      placement: 'top',
      title: 'Area laporan',
      body: 'Sebelum Tampilkan, area ini kosong. Setelahnya berisi jumlah dokumen dan tabel laporan.',
    },
  ],
} satisfies GuideDef
