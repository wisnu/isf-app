# SUMMARY — Aset Tetap & Depresiasi (`generalaffair`, Portal Zakat)

**Tanggal**: 2026-12-06 · **Status**: Fase A (DOCS ONLY — selesai) · **Portal**: `zakat` (`mziss_laz`)
**Dokumen terkait**: `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md` (folder ini). Tidak ada kode aplikasi, file legacy, atau DB yang diubah.

## 1. Cakupan & Kompleksitas
- **4 menu legacy** di `personalia.mnu` + popup `asset/*`:
  1. `Parameter › Jenis Asset` (`qFixedAssetType`, `fFixedAssetType` + 9 `GLInterfaceMember`)
  2. `Aset dan Alat Tulis Kantor › List Asset` (`qFixedAsset`, `fFixedAsset`, `fEditFixedAsset` termasuk penghapusan, `fFixedAssetView` + riwayat penyusutan)
  3. `Aset dan Alat Tulis Kantor › Proses Depresiasi Asset` (`fDepreciation`)
  4. `Laporan › Laporan Daftar Aset` (`fLapAset` + export Excel)
- **Kompleksitas**: **TINGGI** (10 tabel `personalia.*`, pemetaan 9 GL interface, jadwal penyusutan multi-bulan dengan pembulatan bulan akhir, serta posting jurnal double-entry `GT` ke `transaction.*`). Rekomendasi model builder/review: `inherit` / `pro`.

## 2. Kondisi DB Dev (`mziss_laz_dev` & `isf_auth_zakat_dev`)
- Semua tabel aset di `personalia.*` sudah ada & sequence `personalia.seq_*` sinkron (`seq = MAX(pk)`): `fixedassettype` (23), `glinterfacecontainer` (19), `glinterfacemember` (171), `depreciableasset` (187), `fixedasset` (187), `depreciationprocesslog` (33), `assettransaction` (6.891), `assettransactionitem` (6.891).
- Seluruh 187 aset di dev ber-`branchcode = '001'` (dari 5 cabang di `transaction.branchlocation`: `001`–`005`); 72 aktif, 70 jatuh tempo `<= 2026-12-31`, 35 dihapuskan. Tidak ada FK DB constraint antar tabel aset.
- Anomali dev: `fixedassettype` id 21–26 punya `isdepreciable = NULL` (id 24 `fatypedepreciationtime = 0`); `COST_K_WA` pada `glinterfacemember` diisi `'NA'`; beberapa aset `'T'` punya `fundentity = 0`; terlihat efek bug `lastdeprdate > nextdeprdate`.
- `isf_auth_zakat_dev`: role `ADM`, `GA`, `SPVGA`, `QAC` sudah ada; `SPVGA` sudah memiliki izin `finance.monitoring.authorization`.

## 3. Integrasi GL Lintas Aplikasi (`core/`) & Risiko Utama
- **Temuan Kritis Lintas App**: `fDepreciation_data.py` → `InventoryScp.py:SendTransaction()` memanggil **lintas aplikasi ke `docs/legacy-apps/core/`** (`AppInterface/ExternalTransaction.CreateTransaction`, kode `GT`, `subsystemcode='ADM'`) → `Transaction.py` (`AutoApproval`, `CreateJournal`) → `transaction_handler.py` → `accountingapi.py` (`CreateDirectJournalItems`, `SystemAutoPost`).
- Proses tersebut menulis ke `transaction.{transaction, transactionitem, externaltransaction, transhistoryofchanges, transactionbatch, journalblock, journal, journalitem}` dengan **`accountinstance_id`** (`transaction.accountinstance`) dan cek tutup buku **`transaction.accountingday` (`periode_status='A'`)**.
- **Catatan integrasi**: `apps_zakat/api-python` sudah punya pola menulis `GT` ke `transaction.*` (`finance/transaction/general/service.py`), tetapi **belum** mengisi `accountinstance_id` (wajib bagi Trial Balance/Neraca `report-api`), `isposted='T'`, `transactionbatch`, maupun cek `accountingday`. Sementara modul **Tutup Buku / `CloseDay` (`dailybalance` rollup)** di `core/` memang belum dimigrasi dan butuh analisis terpisah di `core/`.
- **Risiko Keamanan & Bug Legacy**:
  1. Legacy tidak memfilter cabang di List/Edit/View/Laporan (kecuali `fDepreciation`).
  2. Legacy depresiasi self-approved (`InputUser = AuthUser`), mempercayai nominal/tanggal dari paket client, dan tanpa lock `FOR UPDATE` (rawan double-posting).
  3. Bug legacy: `InventoryScp.py:416-417` salah isi `LastDeprDate` saat tgl > 15; `InitValue / 0` crash saat masa manfaat 0; edit aset tidak update `BookValue`/`DepreciationValue`; SQL string interpolation.

## 4. Keputusan Terbuka untuk User (Rincian di `specs.md §7`)
1. **O1**: Proses depresiasi via maker-checker `otorisasi` (**rekomendasi**) atau eksekusi langsung?
2. **O2**: CRUD master aset hybrid (registrasi langsung, penghapusan/ubah nilai via `otorisasi` — **rekomendasi**), semua via `otorisasi`, atau semua langsung?
3. **O3**: Hak aksi `SPVGA` di `role_menu_permission`: hanya `view/detail` + approval (**rekomendasi**) atau penuh `view/tambah/edit`?
4. **O4**: Perbaiki bug `SetInitialValue` (`d > 15` → bulan berikut, tolak masa manfaat 0 jika depresiasi) (**rekomendasi**) vs ikuti legacy?
5. **O5**: Berikan akses Laporan Daftar Aset ke `QAC` (konsisten GA — **rekomendasi**) atau `ADM;GA;SPVGA` saja?
6. **O6**: Validasi GL `COST_K_WA` (`'NA'` di dev) saat proses depresiasi + lengkapi seed COA (**rekomendasi**) atau wajib saat buat jenis aset?
7. **O7**: Lanjutkan implementasi posting `GT` lengkap dengan `accountinstance_id` & cek `accountingday` sambil memisahkan migrasi penuh `CloseDay`/`dailybalance` ke analisis `core/` (**rekomendasi**)?
8. **O8**: Buat ADR-0003 jika O1/O2 memakai gate `generalaffair` di `otorisasi` (**rekomendasi**)?
