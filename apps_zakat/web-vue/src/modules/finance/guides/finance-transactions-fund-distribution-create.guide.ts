import type { GuideDef } from '@/shared/guide/types'

export default {
  id: 'finance-transactions-fund-distribution-create',
  version: 1,
  title: 'Input Penyaluran Dana',
  routes: ['finance-transactions-fund-distribution-edit'],
  menu_key: 'finance.transactions.fund_distribution',
  steps: [
    {
      title: 'Mencatat dana keluar',
      body: 'Halaman ini mencatat penyaluran dana. Urutannya: isi informasi transaksi, pilih jenis pembayaran dan sumber dana, tambahkan item penyaluran, lalu Simpan & Submit. Halaman yang sama dipakai untuk mengedit draft.',
    },
    {
      target: 'fund-distribution.info',
      placement: 'right',
      title: 'Informasi transaksi',
      body: 'Tanggal dan Keterangan wajib diisi. No. Referensi, Dibayarkan Kepada, dan Diterima Dari bersifat opsional.',
    },
    {
      target: 'fund-distribution.payment',
      placement: 'right',
      title: 'Jenis pembayaran & sumber dana',
      body: 'Pilih tab jenis pembayaran. Untuk Bank atau Kas Kecil pilih rekeningnya; Kas Cabang dipilih otomatis sesuai cabang Anda; untuk Aset isi Kode Aset. Sumber Dana wajib dipilih.',
    },
    {
      target: 'fund-distribution.add-item',
      placement: 'bottom',
      title: 'Tambah item',
      body: 'Tambahkan satu baris per produk penyaluran, lalu isi Produk dan Jumlah. Untuk produk zakat, Ashnaf juga wajib diisi. Pintasan keyboard: Alt+N.',
    },
    {
      target: 'fund-distribution.items',
      placement: 'left',
      title: 'Rincian penyaluran',
      body: 'Kolom Produk dan Jumlah wajib; Keterangan dan Kode Anggaran opsional. Ikon tong sampah menghapus baris.',
    },
    {
      target: 'fund-distribution.limit',
      placement: 'top',
      title: 'Perkiraan otorisasi',
      body: 'Setelah item ditambahkan, kartu ini menunjukkan total dan apakah transaksi langsung efektif atau memerlukan otorisasi sesuai limit Anda.',
    },
    {
      target: 'fund-distribution.submit',
      placement: 'top',
      title: 'Simpan & Submit',
      body: 'Mengirim transaksi ke Otorisasi (pada mode edit tombolnya Update & Submit). Tombol aktif setelah ada minimal satu item.',
    },
  ],
} satisfies GuideDef
