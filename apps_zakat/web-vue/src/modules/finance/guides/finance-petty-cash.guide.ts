import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-petty-cash',
  version: 1,
  title: 'Rekening Kas Kecil',
  menu_key: 'finance.petty_cash',
  steps: [
    {
      title: 'Daftar rekening kas kecil',
      body: 'Halaman ini menampilkan rekening kas kecil (petty cash) milik LAZ beserta pemegang, jenis dana, dan saldonya. Tambah, ubah, dan hapus diajukan lewat Otorisasi.',
    },
    {
      target: 'cash-account-list.summary',
      placement: 'bottom',
      title: 'Jumlah dan total saldo',
      body: 'Jumlah Rekening menghitung semua rekening yang cocok dengan pencarian. Total Saldo IDR hanya menjumlahkan rekening rupiah di halaman tabel yang sedang tampil.',
    },
    {
      target: 'cash-account-list.search',
      placement: 'bottom',
      title: 'Cari rekening',
      body: 'Ketik nomor, nama, atau kode kas untuk menyaring daftar.',
    },
    {
      target: 'cash-account-list.pagination',
      placement: 'bottom',
      title: 'Jumlah data dan halaman',
      body: 'Jumlah rekening dan tombol halaman ada di atas tabel.',
    },
    {
      target: 'cash-account-list.table',
      placement: 'top',
      title: 'Daftar dan aksi',
      body: 'No. Rekening, nama, kode kas, cabang, valuta, pemegang, jenis dana, saldo, dan status Aktif atau Non-aktif. Ikon pensil (Ubah) dan tempat sampah (Hapus) hanya tampil bila Anda berhak. Rekening yang sudah punya transaksi atau saldo tidak dapat dihapus.',
    },
    {
      target: 'cash-account-list.add',
      placement: 'bottom',
      title: 'Tambah Rekening',
      body: 'Membuka formulir rekening baru. Rekening dibuat setelah pengajuan disetujui.',
      audience: { actions: ['tambah'] },
    },
  ],
} satisfies GuideDef
