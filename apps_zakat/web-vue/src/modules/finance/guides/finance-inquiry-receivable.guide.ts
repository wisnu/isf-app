import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-inquiry-receivable',
  version: 1,
  title: 'Piutang Karyawan / Non Karyawan',
  menu_key: 'finance.inquiry.receivable',
  steps: [
    {
      title: 'Histori piutang',
      body: 'Halaman ini menampilkan histori mutasi rekening piutang per debitur. Data tidak dimuat otomatis; klik Tampilkan setelah memilih filter.',
    },
    {
      target: 'receivable-inquiry.account',
      placement: 'bottom',
      title: 'Rekening Piutang',
      body: 'Pilih rekening dari kelompok Karyawan atau Non Karyawan.',
    },
    {
      target: 'receivable-inquiry.period',
      placement: 'bottom',
      title: 'Periode',
      body: 'Isi Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'receivable-inquiry.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Memuat mutasi rekening pada periode terpilih.',
    },
    {
      target: 'receivable-inquiry.export',
      placement: 'bottom',
      title: 'Export',
      body: 'Mengunduh hasil ke Excel. Aktif setelah data ditampilkan.',
    },
    {
      target: 'receivable-inquiry.summary',
      placement: 'bottom',
      title: 'Ringkasan saldo',
      body: 'Saldo Awal, Total Debet, Total Kredit, dan Saldo Akhir untuk periode tersebut.',
    },
    {
      target: 'receivable-inquiry.table',
      placement: 'top',
      title: 'Daftar transaksi',
      body: 'Mutasi piutang per tanggal. Paginasi ada di atas tabel.',
    },
  ],
} satisfies GuideDef
