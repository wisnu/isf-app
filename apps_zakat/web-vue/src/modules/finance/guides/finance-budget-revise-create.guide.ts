import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-budget-revise-create',
  version: 1,
  title: 'Tambah Anggaran',
  menu_key: 'finance.budget.revise',
  steps: [
    {
      title: 'Menambah item anggaran baru',
      body: 'Isi semua kolom bertanda *, lalu klik Ajukan Anggaran. Anggaran tercatat setelah disetujui supervisor di Otorisasi.',
    },
    {
      target: 'budget-revise-create.owner-period',
      placement: 'bottom',
      title: 'Pemilik dan periode',
      body: 'Pilih Pemilik Anggaran dahulu; Periode baru bisa dipilih setelahnya.',
    },
    {
      target: 'budget-revise-create.code',
      placement: 'bottom',
      title: 'Kode Budget',
      body: 'Kode untuk anggaran ini, mis. BUD-001. Kelompok Kegiatan dan Rincian Kebutuhan diisi pada kolom di bawahnya.',
    },
    {
      target: 'budget-revise-create.amount',
      placement: 'top',
      title: 'Nilai Anggaran',
      body: 'Isi angka tanpa Rp.',
    },
    {
      target: 'budget-revise-create.submit',
      placement: 'top',
      title: 'Ajukan Anggaran',
      body: 'Mengirim ke antrean Otorisasi. Setelah berhasil, tersedia tautan Lihat Otorisasi atau Tambah Anggaran Lain.',
    },
  ],
} satisfies GuideDef
