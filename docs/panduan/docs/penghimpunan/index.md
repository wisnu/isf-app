# Penghimpunan — Peta Menu & Hak Akses

Menu **Penghimpunan** dipakai untuk mengelola donatur, ZIS Account Manager (ZIS AM),
target penghimpunan, pesan notifikasi, parameter, dan laporan.

!!! info "Siapa yang bisa mengakses"
    Menu yang tampil di layar Anda tergantung peran:
    **Administrator**, **Penghimpunan** (staf input), **Supervisor Penghimpunan**,
    dan **Supervisor Administrasi**.

---

## Peta Menu

| Kelompok menu | Menu | Panduan |
|---|---|---|
| **Kegiatan** | Data Donatur Individu, Data Donatur Korporat | [Donatur](donatur.md) |
| | Konfirmasi Donasi (cetak kwitansi) | [Kwitansi](konfirmasi-donasi-kwitansi.md) |
| | Target Penghimpunan | [Target Penghimpunan](target-penghimpunan.md) |
| | Histori Transaksi Donatur | [Histori Transaksi](histori-transaksi-donatur.md) |
| | Non Aktivasi Donatur | [Non Aktivasi](non-aktivasi-autodebet.md) |
| **ZIS Account Manager** | Data ZIS Account Manager Internal / Independen | [ZIS Account Manager](zis-account-manager.md) |
| **Notifikasi** | Pesan SMS/Email, Pengaturan Pengirim Email, SMS Log | [Notifikasi](notifikasi.md) |
| **Laporan** | 8 laporan penghimpunan | [Laporan](laporan/index.md) |
| **Parameter** | Kantor Wilayah Bank Mandiri, Bidang Pekerjaan Donatur | [Parameter](parameter.md) |

Supervisor menyetujui pengajuan lewat menu **Otorisasi**:
[Otorisasi Data Penghimpunan](otorisasi-data-penghimpunan.md).

---

## Siapa Bisa Apa

| Fitur | Administrator | Penghimpunan | Supervisor Penghimpunan | Supervisor Administrasi |
|---|---|---|---|---|
| Donatur — lihat, tambah, ubah (diajukan) | ✔ | ✔ | ✔ | — |
| Donatur — aktif/nonaktif, Generate NPWZ | ✔ | ✔ | ✔ | — |
| Histori Transaksi Donatur | ✔ | ✔ | ✔ | ✔ (lihat) |
| Non Aktivasi Donatur — proses massal | ✔ | — | ✔ | — |
| Konfirmasi Donasi — cetak kwitansi | ✔ | ✔ | ✔ | ✔ |
| ZIS Account Manager — tambah, ubah, aktif/nonaktif | ✔ | ✔ | lihat saja | — |
| Target Penghimpunan — mengajukan perubahan | ✔ | lihat saja | lihat saja | lihat saja |
| Parameter — tambah, ubah, hapus | ✔ | lihat saja | lihat saja | lihat saja |
| Notifikasi — ubah template | ✔ | lihat saja | ✔ | — |
| Laporan penghimpunan | ✔ | ✔ | ✔ | — |
| **Menyetujui** data donatur & ZIS AM | — | — | ✔ | — |
| **Menyetujui** target penghimpunan | — | — | — | ✔ |

!!! warning "Aturan keamanan yang perlu diketahui"
    - **Pembuat pengajuan tidak dapat menyetujui pengajuannya sendiri.** Persetujuan
      dilakukan orang lain yang berhak.
    - Pengguna yang hanya terdaftar di satu cabang hanya melihat data cabangnya.
    - Perubahan hak akses atau menu baru dari administrator **baru muncul setelah
      logout lalu login kembali**.

!!! note "Perubahan tidak langsung berlaku"
    Tambah/ubah donatur, tambah/ubah ZIS Account Manager, dan ubah target
    **diajukan dulu** dan baru berlaku setelah disetujui supervisor.
    Mengaktifkan/menonaktifkan donatur dan ZIS Account Manager berlaku langsung.
