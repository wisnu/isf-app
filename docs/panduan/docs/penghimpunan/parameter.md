# Parameter Penghimpunan

!!! info "Siapa yang bisa mengakses"
    - Melihat: **Administrator**, **Penghimpunan**, **Supervisor Penghimpunan**, **Supervisor Administrasi**.
    - Tambah, ubah, hapus: **Administrator**.

Dua daftar acuan yang dipakai pada formulir donatur individu:

- **Kantor Wilayah Bank Mandiri** — pilihan *Kantor Wilayah* pada data donatur
- **Bidang Pekerjaan Donatur** — pilihan *Bidang Pekerjaan* pada data donatur, dan bahan pembentuk NPWZ

Perubahan pada halaman ini **berlaku langsung** (tanpa persetujuan).

---

## Melihat Daftar

Buka menu **Penghimpunan** → **Parameter** → pilih daftar yang diinginkan.

<!-- screenshot: parameter-daftar.png — daftar parameter -->

| Daftar | Kolom |
|---|---|
| Kantor Wilayah Bank Mandiri | Kode, Nama Kantor Wilayah |
| Bidang Pekerjaan Donatur | Nama Bidang Pekerjaan, Kode NPWZ |

Cari dengan mengetik nama di kolom pencarian.

---

## Menambah Data

1. Klik **Tambah**.

    <!-- screenshot: parameter-tambah.png — form tambah parameter -->

2. Isi kolom:

    | Kolom | Keterangan | Wajib? |
    |---|---|---|
    | Nama Kantor Wilayah | Maksimal 100 karakter | Ya |
    | Nama Bidang Pekerjaan | Maksimal 60 karakter | Ya |
    | Kode NPWZ | Angka, maksimal 3 digit, contoh `03` (khusus Bidang Pekerjaan) | Tidak |

3. Klik **Simpan**.

---

## Mengubah Data

1. Klik ikon **Ubah** (pensil) pada baris.
2. Perbaiki data.
3. Klik **Simpan**.

!!! tip "Kode NPWZ"
    Mengubah nama Bidang Pekerjaan saja tidak menghapus Kode NPWZ yang sudah ada.

---

## Menghapus Data

1. Klik ikon **Hapus** (tempat sampah) pada baris.
2. Periksa data pada jendela konfirmasi.
3. Klik **Hapus**.

!!! warning "Perhatian"
    Data yang dihapus tidak dapat dipulihkan. Sistem menolak penghapusan
    bila data masih dipakai, dan menolak nama yang sama dengan data lain; pesan tampil di layar.

---

## Catatan Penting

- Tombol **Tambah**, **Ubah**, dan **Hapus** hanya tampil bagi yang berhak.
- Kode NPWZ pada Bidang Pekerjaan dipakai saat [Generate NPWZ](donatur.md#generate-npwz).
