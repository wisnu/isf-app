import type { GuideDef } from '@/shared/guide/types'

/** P1 — Input Penghimpunan Dana (inputer / maker). Draf konten: ditinjau user sebelum merge. */
export default {
  id: 'finance-transactions-fund-collection-create',
  routes: ['finance-transactions-fund-collection-edit'],
  version: 1,
  title: 'Input Penghimpunan Dana',
  menu_key: 'finance.transactions.fund_collection',
  steps: [
    {
      title: 'Mencatat dana masuk',
      body: 'Halaman ini mencatat penerimaan dana (zakat, infaq, wakaf, dll.). Urutannya: isi informasi transaksi, pilih donatur, pilih cara pembayaran, tambahkan produk dana, lalu Simpan & Submit.',
    },
    {
      target: 'fund-collection.info',
      placement: 'right',
      title: 'Informasi transaksi',
      body: 'Tanggal dan Keterangan wajib diisi. Keterangan juga dipakai untuk item yang keterangannya dikosongkan.',
    },
    {
      target: 'fund-collection.donor',
      placement: 'right',
      title: 'Donatur (opsional)',
      body: 'Ketik nama atau nomor donatur untuk mencari data donatur. Bila donatur belum terdaftar, isi No. dan Nama Donatur secara manual.',
    },
    {
      target: 'fund-collection.payment',
      placement: 'right',
      title: 'Cara pembayaran',
      body: 'Pilih ke mana dana diterima: Kas Cabang (otomatis sesuai cabang Anda), Bank, Kas Kecil, atau Aset/GL. Untuk Bank dan Kas Kecil, pilih rekeningnya.',
    },
    {
      target: 'fund-collection.add-item',
      placement: 'bottom',
      title: 'Tambah produk dana',
      body: 'Tambahkan satu baris per produk dana (mis. Zakat Maal, Infaq), lalu isi jumlahnya. Pintasan keyboard: Alt+N.',
    },
    {
      target: 'fund-collection.submit',
      placement: 'top',
      title: 'Simpan & Submit',
      body: 'Transaksi dikirim ke Otorisasi. Bila total tidak melebihi limit Anda, transaksi langsung efektif; bila melebihi, transaksi menunggu persetujuan supervisor di menu Otorisasi.\n\nPerkiraan "langsung efektif" atau "memerlukan otorisasi" tampil di atas tombol ini setelah item ditambahkan.',
    },
  ],
  hints: {
    date: {
      title: 'Tanggal',
      body: 'Tanggal dana diterima. Otomatis terisi hari ini; ubah bila mencatat penerimaan hari sebelumnya.',
    },
    'paid-by': {
      title: 'Disetor Oleh',
      body: 'Nama orang yang menyetorkan dana. Otomatis terisi username Anda; ganti bila penyetor orang lain.',
    },
    donor: {
      body: 'Ketik minimal sebagian nama atau nomor donatur. Pencarian dibatasi sesuai akses cabang Anda.',
    },
    'product-branch': {
      title: 'Cabang Produk',
      body: 'Kode cabang pemilik produk dana. Bila berbeda dengan cabang Anda, transaksi dicatat sebagai transaksi antar-cabang.',
    },
  },
} satisfies GuideDef
