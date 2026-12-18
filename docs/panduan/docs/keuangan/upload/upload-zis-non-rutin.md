# Upload ZIS Non Rutin

!!! info "Siapa yang bisa mengakses"
    - **Upload ZIS Non Rutin** (mengunggah file): **Akuntansi**, **Keuangan**, **Administrator**.
    - **Daftar Upload ZIS Non Rutin** (melihat, detail, mengajukan hapus): **Akuntansi**, **Keuangan**,
      **Supervisor Keuangan**, **Administrator**. **Supervisor Akuntansi** hanya dapat melihat dan membuka detail.
    - **Persetujuan** pengajuan dilakukan di menu **Otorisasi** oleh supervisor yang berwenang.

Menu ini dipakai untuk mencatat **penerimaan ZIS dari mutasi rekening koran bank** (Mandiri atau BSI)
secara sekaligus. Anda cukup mengunggah file mutasi yang diunduh dari internet banking; setiap baris kredit
menjadi satu transaksi penerimaan pada rekening bank yang dipilih, dengan produk dan donatur default rekening
tersebut.

---

## Sebelum Mulai

Siapkan file mutasi dari bank sesuai rekening yang akan diunggah:

| Bank | Format file | Yang dibaca |
|---|---|---|
| **Bank Mandiri** | `.xls` / `.xlsx` (unduhan rekening koran) | Baris **Kredit** saja; tanggal dari kolom **Tgl. Val.** |
| **Bank Syariah Indonesia (BSI)** | `.xlsx` / `.xls`, atau `.csv` format lama BSM | Baris kredit (**CR** / **K**) saja |

!!! tip "Tips"
    - Jangan mengubah susunan kolom file dari bank. Sistem mengenali format berdasarkan isi file.
    - Satu file = satu rekening. Pastikan rekening yang dipilih sama dengan rekening pada file mutasi.

---

## Mengunggah File Mutasi

1. Buka menu **Keuangan** → **Upload** → **Upload ZIS Non Rutin**.

    <!-- screenshot: upload-zis-non-rutin-form.png — langkah 1: rekening, file, keterangan -->

2. Pilih **Rekening Bank**. Ketik nomor rekening atau nama bank untuk mencari.
   Kolom **Nama Produk Default** dan **Nama Donatur Default** terisi otomatis dari rekening tersebut.

3. Klik area **Pilih atau seret file mutasi ke sini**, lalu pilih file. Anda juga dapat menyeret file ke area itu.
   Area ini baru aktif setelah rekening dipilih.

4. Isi **Keterangan** batch, misalnya `PENERIMAAN ZIS NON RUTIN DESEMBER 2026`.

5. Klik **Proses Baca File**. Sistem membaca dan memeriksa setiap baris, lalu menampilkan pratinjau.

    | Kolom | Keterangan | Wajib? |
    |---|---|---|
    | Rekening Bank | Rekening kas/bank penerima dana | Ya |
    | File mutasi | File dari bank sesuai tabel di atas | Ya |
    | Keterangan | Keterangan batch (huruf besar, maks. 200 karakter) | Ya |

---

## Memeriksa Pratinjau

<!-- screenshot: upload-zis-non-rutin-preview.png — ringkasan, kartu Valid/Invalid/Grand Total, tabel -->

Pratinjau menampilkan:

- **Ringkasan batch**: rekening bank, produk default, nama file, rentang **Tanggal Mutasi**, jumlah baris,
  dan jumlah donatur (terdaftar, baru, atau masuk ke donatur default).
- Kartu **Valid**, **Invalid**, dan **Grand Total**.
- Tabel transaksi dengan kolom **Status**, **Tanggal**, **Keterangan**, **Donatur**, dan **Nominal**.
  Gunakan tombol **Semua / Valid / Invalid** dan kolom pencarian untuk menyaring baris.

**Kolom Donatur** ditentukan dari nama pengirim pada keterangan mutasi:

| Label | Arti |
|---|---|
| **Terdaftar** | Nama pengirim cocok dengan donatur yang sudah ada |
| **Baru** | Nama pengirim terbaca tetapi belum terdaftar. Donatur individu baru dibuat otomatis saat transaksi diotorisasi |
| **Default** | Nama pengirim tidak terbaca. Transaksi dicatat atas nama **donatur default** rekening |

**Arti status baris tidak valid:**

| Pesan | Penyebab | Yang perlu dilakukan |
|---|---|---|
| Data sudah pernah di upload | Tanggal, keterangan, dan nominal yang sama sudah tercatat | Hapus baris tersebut dari file |
| Tanggal posting … sudah ditutup (tutup buku/hari libur) | Tanggal mutasi jatuh pada hari yang sudah tutup buku atau hari libur | Hapus baris tersebut, atau hubungi Akuntansi |
| Nominal tidak valid | Nominal kosong, nol, atau bukan angka | Periksa file dari bank |
| Format baris tidak valid | Isi baris tidak dapat dibaca (mis. tanggal rusak) | Unduh ulang file dari bank |

!!! warning "Semua baris harus valid"
    Data hanya dapat disimpan bila **tidak ada baris invalid**. Perbaiki file (hapus baris yang bermasalah),
    lalu klik **Baca Ulang**.

---

## Menyimpan dan Mengirim ke Otorisasi

1. Pastikan **Invalid = 0 baris** dan **Keterangan** sudah terisi.
2. Klik **Proses Transaksi** di bagian bawah halaman.
3. Periksa ringkasan pada jendela **Kirim ke Otorisasi?** (keterangan, rekening, jumlah transaksi, grand total),
   lalu klik **Ya, Kirim**.

    <!-- screenshot: upload-zis-non-rutin-konfirmasi.png — jendela Kirim ke Otorisasi? -->

4. Halaman menampilkan **Data ZIS Non Rutin berhasil disimpan** beserta nomor submission:
    - **langsung terotorisasi** bila total masih dalam batas (limit) otorisasi Anda, transaksi langsung tercatat;
    - **menunggu otorisasi** bila melebihi limit. Supervisor menyetujuinya di menu **Otorisasi**.

Klik **Upload Lagi** untuk file berikutnya, atau **Lihat Daftar Upload** untuk melihat batch.

!!! info "Informasi"
    Setelah diotorisasi, setiap baris menjadi satu transaksi penerimaan (kode **SDULBA**) beserta jurnalnya:
    debet rekening bank, kredit rekening produk. Tanggal transaksi = tanggal proses; tanggal mutasi tetap
    tersimpan sebagai tanggal aktual.

---

## Melihat Daftar Upload

Buka menu **Keuangan** → **Upload** → **Daftar Upload ZIS Non Rutin**, atau klik **Daftar Upload** di halaman upload.

<!-- screenshot: upload-zis-non-rutin-daftar.png — daftar batch -->

| Kolom | Keterangan |
|---|---|
| Tgl Upload | Tanggal batch dibuat |
| File | Nama file mutasi yang diunggah |
| Keterangan | Keterangan batch |
| Bank / Rekening | Bank, nomor, dan nama rekening |
| Jumlah Item | Jumlah transaksi dalam batch |
| Total Nominal | Total penerimaan |
| User Upload | Pengguna yang mengunggah |
| Status | **Approved**, **Pending**, **Diproses**, atau **Gagal** |

Gunakan filter **Dari** / **Sampai** dan kolom **Cari File / Keterangan** untuk mencari batch.
Daftar ini juga menampilkan batch lama yang diunggah dari aplikasi sebelumnya.

Klik **Lihat Detail** untuk membuka rincian batch: nomor transaksi, tanggal, keterangan, nama donatur,
status donatur, nominal, serta siapa yang mengunggah dan menyetujui.

---

## Menghapus Batch (Rollback)

Gunakan bila batch salah unggah. Penghapusan **membalik seluruh transaksi dan jurnal** batch tersebut.

1. Di **Daftar Upload ZIS Non Rutin**, klik ikon **Hapus & Rollback Batch** pada baris batch.
   Atau buka **Lihat Detail**, lalu klik **Ajukan Hapus** di kanan atas.
2. Baca jendela **Konfirmasi Hapus Batch**, lalu klik **Ajukan Hapus**.
3. Pengajuan masuk ke menu **Otorisasi**. Batch baru benar-benar dihapus setelah disetujui supervisor.

!!! warning "Perhatian"
    - Batch **tidak dapat dihapus** bila tanggal transaksinya sudah **tutup buku**, atau datanya tidak
      konsisten (sering terjadi pada batch lama dari aplikasi sebelumnya). Alasannya tampil sebagai
      peringatan di halaman **Lihat Detail**, dan tombol **Ajukan Hapus** di sana nonaktif.
    - Hanya satu pengajuan hapus per batch yang boleh menunggu. Pengajuan ganda akan ditolak.
    - Penghapusan yang sudah diotorisasi tidak dapat dibatalkan.

---

## Catatan Penting

- Pengunggah **tidak dapat menyetujui** pengajuannya sendiri, baik upload maupun hapus.
- Supervisor melihat pratinjau yang **sama** dengan yang dilihat pengunggah di panel detail menu **Otorisasi**.
- Menu baru muncul setelah Anda **logout lalu login kembali** bila hak akses baru saja diberikan.

---

## Pertanyaan Umum

**Mengapa semua baris di file saya berstatus invalid?**
Biasanya karena file tersebut sudah pernah diunggah (*Data sudah pernah di upload*), atau tanggal mutasinya
sudah tutup buku. Gunakan file mutasi untuk periode yang belum diunggah.

**Tombol Proses Baca File tidak aktif.**
Pastikan rekening bank sudah dipilih dan file sudah dipilih. Bila muncul pesan *format mutasi bank belum
didukung*, rekening tersebut belum bisa diunggah lewat menu ini (saat ini Mandiri dan BSI).

**File .csv saya ditolak.**
Format `.csv` hanya diterima untuk rekening BSI (format lama BSM). Untuk Mandiri gunakan `.xls` / `.xlsx`.

**Apakah donatur baru otomatis dibuat?**
Ya. Nama pengirim berstatus **Baru** dibuat sebagai donatur individu saat transaksi diotorisasi.
