import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-inquiry-cash-advance',
  version: 1,
  title: 'Uang Muka Kegiatan',
  menu_key: 'finance.inquiry.cash_advance',
  steps: [
    {
      title: 'Histori uang muka',
      body: 'Halaman ini menampilkan histori mutasi rekening uang muka karyawan beserta status LPJ-nya.',
    },
    {
      target: 'cash-advance-inquiry.account',
      placement: 'bottom',
      title: 'Rekening Uang Muka',
      body: 'Pilih rekening uang muka yang ingin dilihat.',
    },
    {
      target: 'cash-advance-inquiry.period',
      placement: 'bottom',
      title: 'Periode',
      body: 'Isi Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'cash-advance-inquiry.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Memuat mutasi rekening pada periode terpilih.',
    },
    {
      target: 'cash-advance-inquiry.export',
      placement: 'bottom',
      title: 'Export',
      body: 'Mengunduh hasil ke Excel. Aktif setelah data ditampilkan.',
    },
    {
      target: 'cash-advance-inquiry.summary',
      placement: 'bottom',
      title: 'Ringkasan saldo',
      body: 'Saldo Awal, Total Debet, Total Kredit, dan Saldo Akhir untuk periode tersebut.',
    },
    {
      target: 'cash-advance-inquiry.view-mode',
      placement: 'bottom',
      title: 'Bentuk tampilan',
      body: 'UM ↔ LPJ memasangkan uang muka dengan LPJ-nya; Mutasi menampilkan mutasi rekening apa adanya. Pada tampilan UM ↔ LPJ, saring menurut Semua, Belum LPJ, Menunggu otorisasi, atau Sudah LPJ.',
    },
    {
      target: 'cash-advance-inquiry.table',
      placement: 'top',
      title: 'Tabel',
      body: 'Paginasi ada di atas tabel. Isi tabel mengikuti bentuk tampilan yang dipilih.',
    },
  ],
} satisfies GuideDef
