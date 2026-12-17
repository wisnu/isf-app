# SUMMARY — Inventaris Alat Tulis Kantor (ATK) & 5 Laporan ATK

**Portal**: Zakat (`mziss_laz`, `isf_auth_zakat`) · **Domain**: `generalaffair` · **Status**: Fase B SELESAI di branch `feat/ga-atk-inventory` (belum di-apply ke DB; menunggu review/merge)
**Dokumen**: [MIGRATION_ANALYSIS.md](MIGRATION_ANALYSIS.md) · [specs.md](specs.md) · [plan.md](plan.md)

## Cakupan & Kompleksitas

- **Cakupan (12 fitur)**: 2 master parameter (`Satuan Unit ATK`, `Alat Tulis Kantor` + stok cabang), 5 transaksi inventaris (`Penerimaan`, `Retur`, `Pemakaian`, `Hilang/Rusak`, `Stock Opname`), dan 5 laporan ATK (`Penerimaan`, `Retur`, `Pemakaian`, `Hilang/Rusak`, `Rekap ATK`).
- **Peran**: `ADM`, `GA`, `SPVGA` (master & transaksi; `SPVADM` ikut di master parameter) serta `QAC` (hanya `view` 5 laporan ATK). Seluruh role sudah ada di `isf_auth_zakat_dev`.
- **Kompleksitas**: **TINGGI** — 7 tabel aktif (`personalia.*`) dengan 4 tingkat discriminator (`invtype='N'`, `transactiontype='I'`, `transactionitemtype='I'`, `invtranstype='R'|'T'|'U'|'D'|'S'`, `invtransitemtype='I'|'O'|'S'`), mutasi stok persisten per cabang tanpa jurnal GL, serta beberapa bug integritas di kode legacy.

## Kondisi DB Aktual (`mziss_laz_dev`)

- `personalia.inventoryunit`: 36 baris (`status`: `A`=4, `N`=1, `NULL`=31).
- `personalia.inventory`: 78 baris (semua `invtype='N'`).
- `personalia.inventorystock`: 148 baris — 70 baris `branchcode='001'` (10 nol, 60 >0), **78 baris `branchcode IS NULL` (semua `qty=0`)** akibat typo `stock.Branch_Code` di `fInventory_data.py`.
- `personalia.transaction` (`transactiontype='I'`) & `inventorytransaction`: **51 baris** (`R`=32, `U`=17, `S`=2, `T`=0, `D`=0; semua `branchcode='001'`), membedakan dari 6.891 transaksi aset (`'A'`).
- `personalia.transactionitem` (`transactionitemtype='I'`) & `inventorytransactionitem`: **195 baris** (`I`=77, `O`=34, `S`=84; `qty` `0`–`5.599.000`).
- Tabel kosong/historis: `invreceivetransaction` (0), `normalinventory` (0), `normalinvreceive` (0), `normalinvretur` (0), `innormalinvtransactitem` (0), `normalinvtransactitem` (20), `outnormalinvtransactitem` (1). **0 FK & 0 UNIQUE constraint** pada seluruh 12 tabel.

## Risiko Integritas Stok & Keamanan Utama

1. **Bug Stock Opname Edit (`fStockOpname_data.py`)**: `#oTran.DeleteAllTransactItems()` dikomentari — edit opname tidak membalik stok lama dan menggandakan item.
2. **Tanpa Validasi `qty > 0` & Row Lock**: `qty` negatif di legacy membalik arah `QtyAdd`/`QtySubstract`; belum ada `SELECT ... FOR UPDATE` pada `inventorystock`.
3. **Bug Laporan Rekap (`fLapRekapATK_data.py`)**: alias `R` (Terima) dan `T` (Retur) **tertukar** saat menghitung `StokAwal` pra-periode, rawan double-count di hari opname, dan query N+1.
4. **Branch Bypass & SQLi**: 5 list transaksi dan 5 laporan legacy tidak memfilter `branchcode`; form transaksi menerima `BranchCode` dari client; query laporan/OQL memakai string interpolation `%`.
5. **Formula Injection & Dead Code**: export Excel legacy tanpa `safe_cell()`; `fInventory_data.py` punya dead code otorisasi (`HR003`/`HR004`); `fStockOpnameATK`, `MnuPemakaianATK`, `pMnuInventoryUnit` duplikat/rusak.

## Keputusan Terbuka (Butuh Konfirmasi User Sebelum Implementasi)

1. **Edit/Void Transaksi & Stock Opname**: *(Rek. A)* 4 transaksi mutasi boleh di-edit hanya sebelum tanggal Stock Opname terakhir (dengan `FOR UPDATE` + cek stok ≥ 0); **Stock Opname immutable** setelah simpan; tanpa DELETE fisik. *(Opsi B: edit bebas semua tipe.)*
2. **Maker-Checker (SPVGA)**: *(Rek. A)* Direct write teraudit (`inputuser`/`edituser`, `FOR UPDATE`, kontrol role menu) sesuai runtime legacy. *(Opsi B: aktifkan `save-and-submit` otorisasi untuk Stock Opname/Master ATK.)*
3. **Pembersihan 78 Baris `inventorystock` `NULL` & Constraint**: *(Rek. A)* Hapus 78 baris yatim (`branchcode IS NULL AND qty=0`) + tambah `UNIQUE (invid, branchcode)` & `NOT NULL branchcode`. *(Opsi B: biarkan, filter di query.)*
4. **Logika Rekap ATK (`fLapRekapATK`)**: *(Rek. A)* Perbaiki bug swap `R`/`T`, pakai acuan opname terakhir + batas `transactionid` agar transaksi hari opname tidak double-count. *(Opsi B: mutasi murni periode + kolom penyesuaian opname.)*
5. **Penomoran `transactionno` & Label `ponumber`**: *(Rek. A)* Auto-generate server via `custom_idgen` (`TRANSACTION`), read-only di UI; standarkan label ke `"No. PO / Invoice"`. *(Opsi B: input manual.)*
6. **Tabel Legacy Kosong (`invreceivetransaction`/`normalinv*`)**: *(Rek. A)* Tetap pakai 7 tabel aktif sesuai `.mdt`; `normalinvtransactitem` dibiarkan arsip read-only.
7. **Visibilitas Cabang `QAC` & `SPVGA`**: *(Rek. A)* Terapkan `resolve_branch()` di semua endpoint termasuk 5 laporan; `QAC`/`SPVGA` pusat memakai `branch_access='all'` di profil user.
8. **Konsolidasi Menu & Dead Files**: *(Rek. A)* Gabung 2 menu daftar ATK menjadi 1 halaman Master ATK + stok cabang; abaikan `fStockOpnameATK`, `MnuPemakaianATK`, `pMnuInventoryUnit`.

## Status Implementasi Fase B (2026-12-06)

Keputusan #1–#8 = Opsi A (terkunci). Deviasi dari plan awal:
- Migration bernama `personalia/002_inventorystock_integrity.sql` (bukan `V001__...`); hanya inventorystock (NOT NULL + UNIQUE(invid, branchcode)) + index laporan. UNIQUE `invunitcode`/`invcode` & backfill `inventoryunit.status` TIDAK dibuat (di luar keputusan terkunci) — butuh keputusan terpisah.
- E2E: `testing/api-e2e/e2e-ga-atk-inventory.sh` (bukan `e2e-ga-atk.sh`). Seed: `seed-menu-ga-atk-inventory.sql`.
- Tambah BFF `GET /api/generalaffair/stationery/branches/lookup` untuk filter cabang (role laporan QAC).
- Rekap menambah field `opname_adjustment_qty`; PUT divalidasi atas stok bersih per item; tanggal opname = tolak edit bila tanggal lama/baru <= opname terakhir cabang.
- Yang BELUM: apply SQL ke DB dev, E2E dijalankan di stack hidup, user guide.
