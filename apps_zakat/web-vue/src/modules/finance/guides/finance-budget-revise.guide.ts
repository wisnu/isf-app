import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-budget-revise',
  version: 1,
  title: 'Revisi Anggaran',
  menu_key: 'finance.budget.revise',
  steps: [
    {
      title: 'Revisi anggaran',
      body: 'Pilih Pemilik Anggaran dan Periode, klik Muat Data, lalu ubah atau hapus anggaran yang ada, atau tambah anggaran baru. Semua perubahan diajukan ke Otorisasi.',
    },
    {
      target: 'budget-revise.filter',
      placement: 'bottom',
      title: 'Pemilik dan periode',
      body: 'Kedua isian wajib. Periode baru bisa dipilih setelah Pemilik Anggaran dipilih.',
    },
    {
      target: 'budget-revise.load',
      placement: 'bottom',
      title: 'Muat Data',
      body: 'Menampilkan daftar anggaran sesuai pemilik dan periode. Data tidak dimuat otomatis.',
    },
    {
      target: 'budget-revise.add',
      placement: 'bottom',
      title: 'Tambah',
      body: 'Membuka formulir untuk menambah anggaran baru.',
    },
    {
      target: 'budget-revise.realization',
      placement: 'bottom',
      title: 'Anggaran, Realisasi, Sisa',
      body: 'Sisa = Anggaran dikurangi Realisasi.',
    },
    {
      target: 'budget-revise.actions',
      placement: 'left',
      title: 'Ubah atau hapus',
      body: 'Ikon pensil mengajukan perubahan, ikon tempat sampah mengajukan penghapusan. Baris berlabel "Menunggu otorisasi" tidak bisa diubah atau dihapus sampai pengajuannya diputuskan.',
    },
  ],
} satisfies GuideDef
