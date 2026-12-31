import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'distribution-proposal-list',
  version: 1,
  title: 'Proposal Bantuan Dana',
  menu_key: 'distribution.proposal.list',
  steps: [
    {
      title: 'Catatan proposal yang masuk',
      body: 'Halaman ini mencatat proposal permohonan bantuan dari mustahiq. Saat dibuka, daftar langsung memuat proposal yang diterima sejak awal bulan ini sampai hari ini.',
    },
    {
      target: 'proposal-list.filters',
      title: 'Saring daftar',
      body: 'Rentang tanggal memakai tanggal terima, bukan tanggal proposal. Anda juga bisa menyaring menurut Status: Baru atau Disetujui. Daftar menyesuaikan sendiri setiap kali saringan diubah.',
    },
    {
      target: 'proposal-list.pagination',
      title: 'Jumlah data dan halaman',
      body: 'Bila proposal yang dicari tidak ada, periksa dulu jumlah data di sini lalu longgarkan rentang tanggalnya.',
    },
    {
      target: 'proposal-list.table',
      placement: 'top',
      title: 'Lihat, ubah, atau hapus',
      body: 'Klik Lihat untuk membaca isi proposal. Aksi Ubah dan Hapus hanya tersedia selama statusnya masih Baru.',
    },
    {
      target: 'proposal-list.add',
      title: 'Catat proposal baru',
      body: 'Isi Jenis Program, Mustahiq, kedua tanggal, Deskripsi, dan Nominal. Setelah mustahiq dipilih, perhatikan Jumlah Proposal Sebelumnya. Proposal langsung tersimpan tanpa melalui Otorisasi dan berstatus Baru.',
    },
  ],
  hints: {
    'received-date': {
      title: 'Tanggal Terima',
      body: 'Tanggal proposal diterima. Saringan tanggal di daftar memakai tanggal ini, jadi proposal muncul pada periode terimanya.',
    },
  },
} satisfies GuideDef
