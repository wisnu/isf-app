# Laporan Penghimpunan

!!! info "Siapa yang bisa mengakses"
    **Administrator**, **Penghimpunan**, dan **Supervisor Penghimpunan**.

Buka menu **Penghimpunan** → **Laporan**. Ada 8 laporan penghimpunan:

| Laporan | Menampilkan |
|---|---|
| [Laporan Data Donatur](data-donatur.md) | Daftar donatur individu dan korporat |
| [Laporan Top Donatur](top-donatur.md) | Donatur dengan total donasi terbesar |
| [Laporan Transaksi Per Donatur](transaksi-per-donatur.md) | Riwayat donasi per donatur (Rutin / Non Rutin) |
| [Laporan Target Penghimpunan](target-penghimpunan.md) | Target dan realisasi per produk per tahun |
| [Laporan Upload Data Human Capital](upload-hc.md) | Hasil upload donasi karyawan per batch |
| [Laporan Rekap Data Human Capital](rekap-hc.md) | Rekap donasi karyawan per donatur |
| [Laporan Data ZIS Account Manager](data-zis-am.md) | Daftar ZIS Account Manager |
| [Laporan Target ZIS Account Manager](target-zis-am.md) | Target dan realisasi per ZIS Account Manager |

## Cara Umum

1. Isi filter laporan.
2. Klik **Tampilkan**. Data **tidak tampil otomatis** saat halaman dibuka.
3. Klik **Export Excel** untuk mengunduh (aktif setelah data tampil).

!!! warning "Batasan"
    - Laporan yang memakai rentang tanggal (Top Donatur, Transaksi Per Donatur, Rekap HC) dibatasi
      **maksimal 366 hari**. Di luar itu muncul pesan *Rentang tanggal maksimal 366 hari*.
    - Ekspor Excel dibatasi **100.000 baris**. Bila lebih, sistem menolak; persempit filter.
    - Laporan transaksi hanya memuat transaksi yang **sudah terposting**.
    - Pengguna satu cabang hanya melihat data cabangnya.

!!! note "Catatan"
    Menu laporan baru muncul setelah administrator memberi akses dan Anda **logout lalu login kembali**.
