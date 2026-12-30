import type { GuideDef } from '@/shared/guide/types'

/** Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-reports-general-ledger',
  version: 1,
  title: 'Buku Besar',
  menu_key: 'finance.reports.general_ledger',
  steps: [
    {
      title: 'Tentang Buku Besar',
      body: 'Ringkasan saldo per akun. Dari ringkasan, klik sebuah akun untuk menelusuri mutasi dan saldo berjalannya. Data tidak dimuat otomatis: klik Tampilkan setelah mengatur filter.',
    },
    {
      target: 'general-ledger.filters',
      placement: 'bottom',
      title: 'Atur filter',
      body: 'Cabang: pilih satu cabang atau "Konsolidasi (Semua Cabang)" bila akun Anda diizinkan; selain itu terkunci pada cabang Anda.\nIsi Tanggal Awal dan Tanggal Akhir.',
    },
    {
      target: 'general-ledger.account',
      placement: 'bottom',
      title: 'Pilih akun',
      body: 'Ketik no. atau nama akun untuk mencari. Biarkan "Semua akun" untuk ringkasan seluruh akun, atau pilih satu akun untuk langsung melihat mutasinya.',
    },
    {
      target: 'general-ledger.hide-idle',
      placement: 'bottom',
      title: 'Akun tanpa mutasi',
      body: 'Centang untuk menyembunyikan akun yang tidak punya mutasi pada periode ini agar daftar lebih pendek.',
    },
    {
      target: 'general-ledger.show',
      placement: 'bottom',
      title: 'Tampilkan',
      body: 'Menerapkan filter. Bila filter diubah setelahnya, muncul pengingat untuk mengklik Tampilkan lagi.',
    },
    {
      target: 'general-ledger.result',
      placement: 'top',
      title: 'Hasil laporan',
      body: 'Setelah Tampilkan, ringkasan akun muncul di sini. Klik sebuah akun untuk melihat detail mutasi; tombol kembali membawa Anda ke ringkasan.',
    },
    {
      target: 'general-ledger.export',
      placement: 'bottom',
      title: 'Export',
      body: 'Pilihan: Ringkasan (.xlsx), Detail akun yang sedang dibuka (.xlsx), serta Detail lengkap (.xlsx atau .csv). Export dapat dipakai tanpa menampilkan laporan. Detail lengkap diproses di belakang layar dan hasilnya muncul di menu Unduhan.',
    },
  ],
} satisfies GuideDef
