import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-master-budget-owner',
  version: 1,
  title: 'Pemilik Anggaran',
  menu_key: 'finance.parameter.budget_owner',
  steps: [
    {
      title: 'Master pemilik anggaran',
      body: 'Daftar pemilik / penanggung jawab anggaran. Penambahan, perubahan, dan penghapusan diajukan lewat Otorisasi.',
    },
    {
      target: 'budget-owner.add',
      placement: 'bottom',
      title: 'Tambah',
      body: 'Membuka formulir pemilik anggaran baru.',
      audience: { menu_key: 'finance.parameter.budget_owner.create' },
    },
    {
      target: 'budget-owner.toolbar',
      placement: 'bottom',
      title: 'Cari',
      body: 'Ketik kode atau nama pemilik untuk menyaring daftar. Jumlah data dan halaman ada di atas tabel.',
    },
    {
      target: 'budget-owner.name',
      placement: 'bottom',
      title: 'Hierarki',
      body: 'Tanda ↳ menunjukkan pemilik yang berada di bawah pemilik lain. Kolom Level menunjukkan tingkatnya.',
    },
    {
      target: 'budget-owner.type',
      placement: 'bottom',
      title: 'Tipe: Detail atau Induk',
      body: 'Detail dan Induk ditampilkan sebagai label pada kolom ini.',
    },
    {
      target: 'budget-owner.actions',
      placement: 'left',
      title: 'Ubah atau hapus',
      body: 'Ikon pensil mengubah dan ikon tempat sampah menghapus pemilik anggaran. Ikon hanya tampil bila Anda berhak.',
    },
  ],
} satisfies GuideDef
