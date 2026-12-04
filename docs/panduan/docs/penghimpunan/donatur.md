# Data Donatur Individu & Korporat

!!! info "Siapa yang bisa mengakses"
    **Administrator**, **Penghimpunan**, dan **Supervisor Penghimpunan**
    (lihat, tambah, ubah). Persetujuan dilakukan oleh **Supervisor Penghimpunan**.

Halaman ini mengelola data donatur perorangan (**Data Donatur Individu**) dan
perusahaan/organisasi (**Data Donatur Korporat**). Tambah dan ubah data
**diajukan dahulu** dan menunggu persetujuan supervisor.

---

## Melihat Daftar Donatur

Buka menu **Penghimpunan** → **Kegiatan** → **Data Donatur Individu** (atau **Data Donatur Korporat**).

<!-- screenshot: donatur-daftar.png — daftar donatur -->

| Kolom | Keterangan |
|---|---|
| No. Donatur | Nomor donatur (baru ada setelah pengajuan disetujui) |
| Nama / Nama Perusahaan | Nama donatur |
| Tgl Bergabung | Tanggal bergabung |
| Telepon | Nomor telepon/HP |
| Status | **Aktif** atau **NonAktif** |
| Aksi | Ikon Generate NPWZ, Histori Transaksi, Ubah, NonAktifkan/Aktifkan |

**Mencari data:** ketik nama, nomor donatur, atau nomor telepon di kolom pencarian.
Gunakan pilihan **Semua Status** untuk menyaring Aktif atau NonAktif.

Donatur dengan perubahan yang belum disetujui diberi tanda **Menunggu otorisasi**.
Selama tanda itu ada, tombol **Ubah** nonaktif. Pengajuan donatur baru yang belum
disetujui ditampilkan sebagai pemberitahuan di atas daftar dan belum muncul di tabel.

---

## Menambah Donatur Baru

1. Klik tombol **Tambah** di pojok kanan atas.

    <!-- screenshot: donatur-tambah.png — form tambah donatur -->

2. Isi data pada formulir. Kolom bertanda **\*** wajib diisi.

    **Donatur Individu**

    | Bagian | Isi |
    |---|---|
    | Data Personal | **Nama\***, Nomor KTP, Jenis Kelamin, Tanggal Bergabung, Tempat/Tanggal Lahir, Agama, NPWP, NPWZ, Status, Jenis Donatur, ZIS Account Manager |
    | Pekerjaan | Kantor Wilayah, Unit Kerja, Posisi, Bidang Pekerjaan, Jenis Bidang Usaha, Nama Perusahaan, Jabatan |
    | Alamat & Kontak | Negara, Provinsi, Kota, Kode Pos, Kecamatan, Kelurahan, Alamat Jalan, No. Telepon, No. HP, Email, Fax |
    | Keluarga | Kepemilikan Rumah, Status Pernikahan, Nama Pasangan, Jumlah Anak |
    | Alamat Kantor | Provinsi, Kota, Kecamatan, Kelurahan, Alamat, Telepon, Kode Pos kantor |
    | Rekening Bank & Komitmen Donasi | Klik **Tambah** untuk menambah baris |

    **Donatur Korporat**

    | Bagian | Isi |
    |---|---|
    | Profil Perusahaan | **Nama Perusahaan\***, Tipe Korporat, Jenis Bidang Usaha, SIUPP, Tanggal Bergabung, NPWP, NPWZ, Status, ZIS Account Manager |
    | Alamat Perusahaan | Negara, Provinsi, Kota, Kode Pos, Kecamatan, Kelurahan, Alamat Jalan, Telepon, Fax |
    | Contact Person | Nama CP, Telepon CP, HP CP, Email CP |
    | Rekening Bank & Komitmen Donasi | Klik **Tambah** untuk menambah baris |

3. Klik **Simpan & Ajukan**.

!!! note "Setelah diajukan"
    Data **tidak langsung tersimpan**. Pengajuan menunggu persetujuan
    **Supervisor Penghimpunan** ([lihat panduannya](otorisasi-data-penghimpunan.md)).
    Donatur baru mendapat nomor donatur setelah disetujui.

!!! warning "Perhatian"
    Jika Jenis Donatur dipilih **Karyawan Internal**, kolom **NIP** wajib diisi.

---

## Mengubah Donatur

1. Klik ikon **Ubah** (pensil) pada baris donatur.
2. Ubah data yang perlu diperbaiki. Kolom **Status** tidak bisa diubah di sini
   (gunakan Aktifkan/NonAktifkan di bawah).
3. Klik **Simpan & Ajukan Perubahan**.

Perubahan berlaku setelah disetujui. Jika donatur masih punya pengajuan yang
menunggu, Anda harus menunggu pengajuan itu disetujui atau ditolak lebih dulu.

---

## Mengaktifkan / Menonaktifkan Donatur

1. Klik ikon **NonAktifkan** (atau **Aktifkan** bila donatur sedang nonaktif) pada baris donatur.
2. Klik tombol konfirmasi pada jendela yang muncul.

Perubahan status **berlaku langsung** tanpa menunggu persetujuan.

---

## Generate NPWZ

NPWZ dibentuk dari **Bidang Pekerjaan**, **Bidang Usaha**, dan **NPWP** donatur,
sehingga data itu harus lengkap lebih dulu.

1. Klik ikon **Generate NPWZ** (tanda #) pada baris donatur.

    <!-- screenshot: donatur-generate-npwz.png — jendela Generate NPWZ -->

2. Klik **Generate**. Nomor NPWZ yang dihasilkan muncul pada pemberitahuan.

!!! warning "Donatur yang sudah punya NPWZ"
    Jika donatur sudah punya NPWZ, sistem menolak pembuatan ulang. **Administrator**
    dan **Supervisor Penghimpunan** dapat mencentang pilihan **buat ulang** untuk
    menimpa nomor lama; nomor urut baru akan terpakai.

---

## Catatan Penting

- Pengaju tidak dapat menyetujui pengajuannya sendiri.
- Pengguna satu cabang hanya melihat donatur cabangnya.
- Ikon **Histori Transaksi** pada baris membuka [Histori Transaksi Donatur](histori-transaksi-donatur.md)
  untuk donatur tersebut.

## Pertanyaan Umum

**Donatur baru saya belum muncul di daftar.**
Pengajuan belum disetujui. Hubungi Supervisor Penghimpunan.

**Pengajuan saya ditolak, apa yang harus dilakukan?**
Periksa alasan penolakan dari supervisor, lalu ajukan kembali dengan data yang diperbaiki.
