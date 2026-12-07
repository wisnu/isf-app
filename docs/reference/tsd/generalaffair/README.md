# TSD General Affair / Aset — Index

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul **General Affair (Aset, Dokumen, Hubungan Eksternal, ATK)** · untuk review DB & alur proses |
| Nama modul di kode | `generalaffair` — FE `web-vue/src/modules/generalaffair/`, BFF `bff-api/app/modules/generalaffair/`, api-python `api-python/app/modules/generalaffair/` |
| Portal | **Zakat** (`apps_zakat/*`, DB `mziss_laz` / dev `mziss_laz_dev`) |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Format acuan | [`docs/reference/TSD_sample.md`](../../TSD_sample.md) · konvensi cell = [TSD Finance §4](../finance/README.md#cara-membaca) (`A` = Front End, `B` = Back End) |
| Maker-checker | Depresiasi & mutasi aset lewat [mesin otorisasi](../finance/00-authorization.md) (ADR 0004); master aset, dokumen, hubungan eksternal, ATK tulis langsung |

> Dokumen **tidak untuk dieksekusi**. Sumber: kode branch `dev` + skema read-only `mziss_laz_dev`; belum diuji E2E, skema produksi belum dicek.
> Temuan rinci & bukti `file:baris` ada di bagian **Catatan review** tiap dokumen. ✅ = diverifikasi ulang langsung saat penyusunan index.

## 1. Daftar dokumen

| No | Dokumen | Fungsi | Otorisasi | Tabel utama yang ditulis |
|---|---|---|---|---|
| 01a | [01a-assets-master.md](01a-assets-master.md) | Master Aset: jenis aset, aset tetap | – | `personalia.fixedassettype`, `fixedasset`, `depreciableasset`, GL interface |
| 01b | [01b-assets-depreciation-mutation.md](01b-assets-depreciation-mutation.md) | Depresiasi (posting GL) & mutasi/penghapusan aset | `ga_asset_depreciation`, `ga_asset_mutation` | `personalia.transaction`/`assettransaction*`, `transaction.transaction`, `journal*` |
| 02 | [02-document.md](02-document.md) | Dokumen masuk/keluar, disposisi, jenis dokumen | – | `personalia.dokumen*`, `disposisi`, `jenisdokumen` |
| 03 | [03-external-relations.md](03-external-relations.md) | Wilayah, perwakilan, organisasi & kontak eksternal | – | `personalia.regionarea`, `externalorganization`, `externalcontact`, `individu` |
| 04 | [04-stationery.md](04-stationery.md) | ATK: unit, barang, stok, transaksi | – | `personalia.inventory*`, `transaction`, `inventorytransaction*` |

## 2. Tabel yang ditulis (I = INSERT, U = UPDATE, D = DELETE, ○ = lewat otorisasi)

| Tabel | 01a | 01b | 02 | 03 | 04 |
|---|---|---|---|---|---|
| `otorisasi.submission` / `approval_log` |  | ○ |  |  |  |
| `personalia.glinterfacecontainer` / `glinterfacemember` | I / IU |  |  |  |  |
| `personalia.fixedassettype` | IU |  |  |  |  |
| `personalia.fixedasset` / `depreciableasset` | IU | U |  |  |  |
| `personalia.depreciationprocesslog` |  | I |  |  |  |
| `personalia.transaction` / `transactionitem` |  | IU / I |  |  | IU / ID |
| `personalia.assettransaction` / `assettransactionitem` |  | I |  |  |  |
| `transaction.transactionbatch` / `transaction` / `transactionitem` / `externaltransaction` |  | I |  |  |  |
| `transaction.journalblock` / `journal` / `journalitem` / `transhistoryofchanges` |  | I |  |  |  |
| `personalia.dokumen` / `dokumenmasuk` / `dokumenkeluar` |  |  | IU |  |  |
| `personalia.disposisi` / `jenisdokumen` |  |  | IUD |  |  |
| `personalia.regionarea` / `externalorganization` / `individu` |  |  |  | IUD |  |
| `personalia.regionrepresentation` / `externalcontact` |  |  |  | ID |  |
| `personalia.inventoryunit` / `inventory` / `inventorystock` / `inventorytransaction` |  |  |  |  | IU |
| `personalia.inventorytransactionitem` |  |  |  |  | ID |
| `personalia.id_gen` / `custom_idgen` |  |  | IU |  | IU |
| `isf_auth.audit_log` (via BFF) |  |  |  | I | I |

## 3. Ringkasan temuan review

| # | Dok | Temuan | Status |
|---|---|---|---|
| 1 | 01b | Depresiasi tertunggak bisa mustahil diposting: validasi periode menolak tanggal ≤ accountingday aktif − 1, sedangkan jadwal bertanggal 15 bulan lalu | ⚠ |
| 2 | 01b | Angka yang dilihat approver (`payload.summary` saat submit) ≠ angka yang diposting (dihitung ulang dengan `date.today()` saat dispatch), tanpa pembandingan; approver tercatat literal `'OTORISASI'` | ⚠ |
| 3 | 01b | Mutasi nilai saat `seq>0` menghitung `depreciationvalue = nilai_baru / bulan` (bukan sisa/sisa bulan); penghapusan aset tanpa jurnal pelepasan | ⚠ |
| 4 | 01a | Nomor register tanpa lock/unique index; ubah metadata langsung tidak diblok oleh mutasi PENDING (lost update) | ⚠ |
| 5 | 02 | POST dokumen untuk user all-branch mengirim `branch_code=None` → kemungkinan 422; tombol Hapus memanggil DELETE yang tidak ada; nomor register bisa kembar antar jenis | ⚠ |
| 6 | 04 | Presisi/panjang model ≠ DDL (qty, `qtybefore` integer, `inputuser`, `branchcode`) → 500; user all-access tak bisa memilih cabang saat input ATK | ⚠ |
| 7 | 03 | Tanpa FK/UNIQUE; race create perwakilan/kontak vs hapus induk | ⚠ |
