# Notifikasi SMS & Email

!!! info "Siapa yang bisa mengakses"
    - Melihat: **Administrator**, **Penghimpunan**, **Supervisor Penghimpunan**.
    - Mengubah isi template: **Administrator** dan **Supervisor Penghimpunan**.

!!! warning "Aplikasi ini TIDAK mengirim SMS maupun Email"
    Menu **Notifikasi** hanya untuk **mengatur isi template** dan **melihat riwayat** SMS.
    Pengiriman SMS dan Email **belum diaktifkan** di aplikasi ini. Mengubah template
    tidak menyebabkan pesan terkirim.

---

## Menu yang Tersedia

Buka menu **Penghimpunan** → **Notifikasi**:

| Menu | Fungsi |
|---|---|
| Pesan SMS Notifikasi | Isi template SMS ucapan donasi |
| Pesan SMS Ulang Tahun | Isi template SMS ulang tahun |
| Pesan Email Notifikasi | Subjek dan isi template email donasi |
| Pesan Email Ulang Tahun | Subjek dan isi template email ulang tahun |
| Pengaturan Pengirim Email | Melihat alamat email pengirim (hanya lihat) |
| SMS Log | Riwayat SMS (hanya lihat) |
| SMS Log Dihapus | Arsip riwayat SMS yang dihapus (hanya lihat) |

---

## Mengubah Template SMS / Email

1. Buka salah satu menu **Pesan ...**.

    <!-- screenshot: notifikasi-template.png — halaman template -->

2. Ubah **Isi Pesan** (dan **Subjek** untuk email). Jumlah karakter tampil di bawah kolom;
   angka berwarna merah berarti melebihi batas.

    - SMS: maksimal **160 karakter**
    - Subjek email dan isi email: batas ditampilkan di layar

3. Untuk menyisipkan penanda (misalnya nama donatur), klik salah satu tombol di bawah
   **Penanda yang dikenali**.
4. Klik **Simpan**.

Jika tidak ada yang berubah, muncul pesan **Tidak ada perubahan pada template**.
Waktu perubahan terakhir ditampilkan di bawah kotak isi.

!!! note "Template belum ada"
    Bila muncul pesan **Belum ada template aktif untuk jenis pesan ini**, hubungi administrator.

!!! info "Akses lihat saja"
    Jika Anda tidak berhak mengubah, kotak isi hanya terbaca dan tombol **Simpan** tidak tampil.

---

## Melihat Pengaturan Pengirim Email

Buka **Pengaturan Pengirim Email**. Halaman menampilkan **Alamat Email Pengirim**,
atau **Belum dikonfigurasi**. Kata sandi pengirim tidak ditampilkan dan tidak dapat diubah dari aplikasi.

---

## Melihat SMS Log dan SMS Log Dihapus

1. Buka **SMS Log** (atau **SMS Log Dihapus**).
2. Isi **Tanggal Awal**, **Tanggal Akhir**, dan **Jenis SMS** (Semua, SMS Notifikasi Donasi,
   SMS Notifikasi Ulang Tahun, SMS Bebas (Massal), SMS Bebas (Tunggal), SMS Balasan).
3. Klik tombol **Tampilkan**.

<!-- screenshot: sms-log.png — riwayat SMS -->

| Kolom | Keterangan |
|---|---|
| Tanggal | Tanggal dan jam SMS |
| Donatur | Nama donatur |
| Telepon | Nomor telepon (sebagian disamarkan) |
| Jenis | Jenis SMS |
| Pesan | Isi pesan |
| Status, ID Pesan | Hanya di **SMS Log** |
| Dihapus | Hanya di **SMS Log Dihapus** |

---

## Catatan Penting

- Rentang tanggal maksimal **366 hari**.
- Nomor telepon pada log sebagian disamarkan untuk melindungi data donatur.
- Pengguna satu cabang hanya melihat log donatur cabangnya.
- Tidak ada tombol ekspor atau hapus pada log.
