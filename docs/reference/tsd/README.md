# TSD isf-app (Portal Zakat) — Index

Dokumen teknis untuk **review DB yang di-INSERT/UPDATE/DELETE dan alur proses detil**, dipisah **Front End** (Bagian A)
dan **Back End** (Bagian B). Format mengikuti [`../TSD_sample.md`](../TSD_sample.md); konvensi cell di
[finance/README.md §4](finance/README.md#cara-membaca). Versi 1.0 / 2026-12-07, sumber kode branch `dev`.

| Modul | Kode | Index | Dokumen | Maker-checker |
|---|---|---|---|---|
| Finance / Keuangan | `finance` | [finance/](finance/README.md) | 15 (00 mesin otorisasi … 14 histori) | Hampir semua transaksi |
| **Dispatcher otorisasi** (lintas modul) | `dispatcher` | [dispatcher/](dispatcher/README.md) | 4 + index | Katalog SQL tiap dispatcher `entity_type` (2026-12-21) |
| **Laporan & Dashboard** (report-api, read-only) | `report` | [report/](report/README.md) | 6 + index | Katalog SQL tiap laporan/widget + view DWH, zakat & wakaf (2026-12-21) |
| Program / Penyaluran | `distribution` | [program/](program/README.md) | 9 | Tidak |
| Enterprise / Pengaturan Akses | `appadmin` | [enterprise/](enterprise/README.md) | 3 | Tidak |
| Fund / Penghimpunan | `fundraising` | [fund/](fund/README.md) | 7 | Donatur, Account Manager, Target |
| General Affair / Aset | `generalaffair` | [generalaffair/](generalaffair/README.md) | 5 | Depresiasi & mutasi aset |
| HR / Kepegawaian | `hr` | [hr/](hr/README.md) | 8 | Karyawan, penggajian |

Setiap index modul memuat daftar dokumen, peta tabel × dokumen, dan ringkasan temuan review. Semua temuan berasal dari
pembacaan kode + skema read-only `mziss_laz_dev`; belum diuji E2E dan skema produksi belum dicek.
