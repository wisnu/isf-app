# TSD Fund / Penghimpunan — Index

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul **Fund / Penghimpunan** · untuk review DB & alur proses |
| Nama modul di kode | `fundraising` — FE `web-vue/src/modules/fundraising/`, BFF `bff-api/app/modules/fundraising/`, api-python `api-python/app/modules/fundraising/` |
| Portal | **Zakat** (`apps_zakat/*`, DB `mziss_laz` / dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Format acuan | [`docs/reference/TSD_sample.md`](../../TSD_sample.md) · konvensi cell = [TSD Finance §4](../finance/README.md#cara-membaca) (`A` = Front End, `B` = Back End) |
| Maker-checker | Donatur, ZIS Account Manager, Target Penghimpunan lewat [mesin otorisasi](../finance/00-authorization.md) (ADR 0002); fitur lain tulis langsung |

> Dokumen **tidak untuk dieksekusi**. Sumber: kode branch `dev` + skema read-only `mziss_laz_dev`; belum diuji E2E, skema produksi belum dicek.
> Temuan rinci & bukti `file:baris` ada di bagian **Catatan review** tiap dokumen. ✅ = diverifikasi ulang langsung saat penyusunan index.

## 1. Daftar dokumen

| No | Dokumen | Fungsi | Otorisasi | Tabel utama yang ditulis |
|---|---|---|---|---|
| 01 | [01-donor.md](01-donor.md) | Donatur Individu & Korporat (+ NPWZ, non-aktivasi massal) | `donor_individual`, `donor_corporate` | `fund.donor`, `individualdonor`, `corporatedonor`, rekening, komitmen |
| 02 | [02-account-manager.md](02-account-manager.md) | ZIS Account Manager internal/independen | `zisam_internal`, `zisam_external` | `fund.marketer`, `marketertarget` |
| 03 | [03-collection-target.md](03-collection-target.md) | Target Penghimpunan | `collection_target` | `fund.colltarget`, `colltargetperiod` |
| 04 | [04-bsz.md](04-bsz.md) | Bukti Setor Zakat (BSZ) | – | `fund.bsz`, `bszdetail`, `bsztransaction` |
| 05 | [05-notification.md](05-notification.md) | Template notifikasi email | – | `fund.emailbody` |
| 06 | [06-parameter.md](06-parameter.md) | Parameter Bidang Pekerjaan & Wilayah Kerja | – | `fund.fieldofwork`, `workarea` |
| 07 | [07-donation-confirm-export.md](07-donation-confirm-export.md) | Konfirmasi Donasi (hapus/ganti donatur) & Export | – | `transaction.transaction*`, `transhistoryofchanges`, `fund.donortotalfund` |

## 2. Tabel yang ditulis (I = INSERT, U = UPDATE, D = DELETE, ○ = lewat otorisasi)

| Tabel | 01 | 02 | 03 | 04 | 05 | 06 | 07 |
|---|---|---|---|---|---|---|---|
| `otorisasi.submission` / `approval_log` | ○ | ○ | ○ |  |  |  |  |
| `fund.donor` / `individualdonor` / `corporatedonor` | IU |  |  |  |  |  |  |
| `fund.bankaccountlist` / `donorbankaccount` / `donorcommitment` | ID |  |  |  |  |  |  |
| `migration.uploadbatch` / `tmp_donorinactivated` | I |  |  |  |  |  |  |
| `fund.marketer` |  | IU |  |  |  |  |  |
| `fund.marketertarget` |  | ID |  |  |  |  |  |
| `fund.colltarget` / `colltargetperiod` |  |  | IU / U |  |  |  |  |
| `fund.bsz` / `bszdetail` / `bsztransaction` |  |  |  | ID |  |  |  |
| `fund.emailbody` |  |  |  |  | IU |  |  |
| `fund.fieldofwork` / `workarea` |  |  |  |  |  | IUD |  |
| `fund.id_gen` / `custom_idgen` | IU | IU | U | IU | U |  |  |
| `transaction.transaction` / `accounttransactionitem` |  |  |  |  |  |  | UD |
| `transaction.transactionitem` |  |  |  |  |  |  | D |
| `transaction.transhistoryofchanges` |  |  |  |  |  |  | I |
| `fund.donortotalfund` |  |  |  |  |  |  | U |
| `isf_auth.audit_log` (via BFF) | I |  |  |  | I | I |  |

## 3. Ringkasan temuan review

| # | Dok | Temuan | Status |
|---|---|---|---|
| 1 | 01 | Donor legacy tidak bisa diubah: dispatcher/guard update memfilter `donortype='P'`, sedangkan 73.245 donor individu di dev bertipe `'I'` (hanya 1 baris `'P'`) → 422 "tidak ditemukan" | ✅ |
| 2 | 07 | Export date-range: BFF tidak menerapkan scope cabang dan query tanpa filter cabang/`authstatus` → user single-branch bisa mengunduh data donor (PII) semua cabang | ✅ (BFF) |
| 3 | 07 | Hapus/ganti donatur hanya menerima `authstatus='F'`, padahal data aktual `'T'` dan finance baru menulis `'P'` → fitur praktis tak terjangkau; `donortotalfund` hanya digeser bila baris sudah ada | ⚠ |
| 4 | 01 | Approve update menimpa kolom dari snapshot payload (mis. `npwz`) → NPWZ yang di-generate setelah submit bisa tertimpa; `fund.donor.donorno` tanpa unique (95 grup ganda di dev) | ⚠ |
| 5 | 01 | Tidak ada validasi panjang/enum saat submit → DB menolak saat approve, submission kembali PENDING dengan error generik padahal pengaju sudah menerima toast sukses | ⚠ |
| 6 | 04, 03, 06 | BSZ: item transaksi bisa ditautkan berulang, tanpa audit/FK; `colltarget.branchcode` tidak pernah terisi; cek "dipakai" parameter hanya melihat `individualdonor` | ⚠ |
