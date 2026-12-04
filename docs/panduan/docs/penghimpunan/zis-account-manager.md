# ZIS Account Manager (Internal & Independen)

!!! info "Siapa yang bisa mengakses"
    - **Administrator** dan **Penghimpunan**: lihat, tambah, ubah, aktif/nonaktif.
    - **Supervisor Penghimpunan**: lihat saja, dan **menyetujui** pengajuan.

ZIS Account Manager (ZIS AM) adalah petugas yang membawa donatur. Ada dua menu:

- **Data ZIS Account Manager Internal** — berasal dari karyawan lembaga
- **Data ZIS Account Manager Independen** — pihak luar, jenis **Personal** atau **Korporat**

Tambah dan ubah data **diajukan dahulu** dan menunggu persetujuan Supervisor Penghimpunan.

---

## Melihat Daftar

Buka menu **Penghimpunan** → **ZIS Account Manager** → pilih **Internal** atau **Independen**.

<!-- screenshot: zisam-daftar.png — daftar ZIS AM -->

| Kolom | Keterangan |
|---|---|
| Kode | Kode ZIS AM (diberikan setelah pengajuan disetujui) |
| Nama | Nama ZIS AM |
| Jenis | Personal/Korporat (hanya menu Independen) |
| No HP | Nomor HP |
| Alamat | Alamat |
| Supervisor | Atasan ZIS AM |
| Tgl Bergabung | Tanggal bergabung |
| Status | **Aktif** atau **NonAktif** |

Cari dengan kode, nama, atau nomor HP. Saring dengan **Semua Status**.
Baris yang punya perubahan belum disetujui diberi tanda **Menunggu otorisasi**; tombol **Ubah** nonaktif sementara.
Klik ikon **Lihat** untuk melihat detail.

---

## Menambah ZIS AM

1. Klik **Tambah**.

    <!-- screenshot: zisam-tambah.png — form tambah ZIS AM -->

2. Isi formulir. Kolom bertanda **\*** wajib diisi.

    **Internal**

    | Kolom | Keterangan |
    |---|---|
    | Karyawan\* | Cari dengan NIP atau nama karyawan. Nama, No HP, dan Alamat terisi otomatis dari data karyawan |
    | Supervisor | Pilih atasan, atau **Tanpa supervisor** |
    | Tanggal Bergabung | Tanggal bergabung |

    **Independen**

    | Kolom | Keterangan |
    |---|---|
    | Jenis | **Personal** atau **Korporat** |
    | Nama\*, No HP\*, Alamat\* | Data ZIS AM |
    | Nama Narahubung\*, Telepon Narahubung | Khusus jenis Korporat (nama wajib) |
    | Supervisor, Tanggal Bergabung | Opsional |

3. Isi tabel **Target Tahunan** bila perlu: klik **Tambah Target**, lalu isi **Tahun** dan **Target**.
4. Klik **Simpan & Ajukan**.

!!! note "Setelah diajukan"
    Data belum tersimpan sampai disetujui. Kode ZIS AM diberikan setelah disetujui.

!!! warning "Perhatian"
    Karyawan yang sama tidak dapat didaftarkan dua kali sebagai ZIS AM Internal.
    Nomor HP karyawan harus terisi dan tidak lebih dari 14 karakter.

---

## Mengubah ZIS AM

1. Klik ikon **Ubah** pada baris.
2. Perbaiki data, termasuk target tahunan. Kolom **Realisasi** hanya ditampilkan dan tidak bisa diisi.
3. Klik **Simpan & Ajukan**.

!!! warning "Menghapus baris target"
    Daftar target yang Anda ajukan menggantikan daftar lama. Baris target yang dihapus
    dari formulir ikut hilang setelah pengajuan disetujui.

---

## Mengaktifkan / Menonaktifkan

1. Klik ikon **NonAktifkan** (atau **Aktifkan**) pada baris.
2. Konfirmasi pada jendela yang muncul.

Berlaku **langsung** tanpa persetujuan. Tidak bisa dilakukan jika masih ada pengajuan yang menunggu.

---

## Catatan Penting

- Pengaju tidak dapat menyetujui pengajuannya sendiri.
- Pengguna satu cabang hanya melihat data cabangnya.
- Persetujuan: [Otorisasi Data Penghimpunan](otorisasi-data-penghimpunan.md).
