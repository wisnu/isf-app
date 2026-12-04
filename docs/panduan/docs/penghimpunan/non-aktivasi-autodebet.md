# Non Aktivasi Donatur (Autodebet)

!!! info "Siapa yang bisa mengakses"
    **Administrator** dan **Supervisor Penghimpunan**.

Halaman ini menonaktifkan **banyak donatur sekaligus**: donatur individu aktif
(bukan karyawan internal) yang donasi terakhirnya jatuh pada atau sebelum batas tanggal
yang Anda tentukan.

!!! warning "Perhatian"
    Daftar mencakup **seluruh donatur individu aktif**, tidak terbatas pada donatur autodebet.
    Periksa daftar dengan teliti sebelum memproses.

---

## Menampilkan Daftar Calon

1. Buka menu **Penghimpunan** → **Kegiatan** → **Non Aktivasi Donatur**.

    <!-- screenshot: non-aktivasi-filter.png — filter batas tanggal -->

2. Isi **Batas Tanggal Donasi Terakhir**. Awalnya terisi 3 bulan sebelum hari ini.
3. Klik **Tampilkan**.

| Kolom | Keterangan |
|---|---|
| Tgl Transaksi Terakhir | Tanggal donasi terakhir donatur |
| ID Donatur | Nomor donatur |
| Nama Donatur | Nama donatur |

Klik **Ekspor Excel** bila ingin menyimpan daftar sebelum memproses.

---

## Memproses Non Aktivasi

1. Setelah daftar tampil, klik **Proses Nonaktifasi**.

    <!-- screenshot: non-aktivasi-konfirmasi.png — jendela konfirmasi -->

2. Ketik **jumlah donatur** yang tertera pada jendela konfirmasi.
3. Klik **Nonaktifkan**.

Pemberitahuan menampilkan jumlah donatur yang dinonaktifkan.

!!! note "Jika jumlah berubah"
    Jika daftar berubah sejak ditampilkan, sistem membatalkan proses dan memuat ulang daftar.
    Periksa daftar baru lalu ulangi.

---

## Catatan Penting

- Donatur yang dinonaktifkan dapat **diaktifkan kembali satu per satu** dari [Data Donatur](donatur.md).
- Tombol **Proses Nonaktifasi** hanya tampil bagi yang berhak.
