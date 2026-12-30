import type { GuideDef } from '@/shared/guide/types'

/** HR — Detail Slip Gaji. Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'hr-payroll-slips-detail',
  version: 1,
  title: 'Detail Slip Gaji',
  menu_key: 'hr.payroll.slips',
  steps: [
    {
      title: 'Rincian satu slip gaji',
      body: 'Halaman ini menampilkan slip gaji yang sudah tercatat dan hanya untuk dilihat. Slip adalah dokumen rahasia, hanya untuk yang bersangkutan.',
    },
    {
      target: 'slip-detail.info',
      placement: 'bottom',
      title: 'Data karyawan dan slip',
      body: 'Berisi identitas karyawan, Rencana Gaji, Cabang, No. Rekening yang disamarkan, dan Tgl Diterima. Periode slip tertulis pada judulnya.',
    },
    {
      target: 'slip-detail.breakdown',
      placement: 'top',
      title: 'Pendapatan, Potongan, Gaji Bersih',
      body: 'Setiap komponen ditampilkan beserta Total Pendapatan dan Total Potongan. Gaji Bersih ada di bagian bawah.',
    },
    {
      target: 'slip-detail.actions',
      placement: 'left',
      title: 'Cetak dan Export Excel',
      body: 'Cetak membuka dialog cetak browser dan hanya mencetak slipnya. Export Excel mengunduh slip sebagai file Excel. Simpan hasilnya di tempat yang aman.',
    },
  ],
} satisfies GuideDef
