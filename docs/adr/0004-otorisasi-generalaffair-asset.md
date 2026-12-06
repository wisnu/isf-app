# ADR-0004: Otorisasi maker-checker Aset Tetap & Depresiasi (`generalaffair`, Portal Zakat)

**Status**: Diterima (2026-12-06 — K1, K2, K8, O1–O8)
**Tanggal**: 2026-12-06
**Portal**: zakat (`mziss_laz`, `isf_auth_zakat`)
**Terkait**: `docs/todos/2026-12-06-002-ga-fixed-asset-depreciation/` (`MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md`) · ADR-0002 (gate approver per-entity) · ADR-0003 (`docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md`, otorisasi HR/GA & `SPVGA`)

## Konteks

Legacy `personalia` (Delphi App Framework) mengeksekusi registrasi/mutasi aset, penghapusan status (`FixedAssetStatus='2'`), dan proses depresiasi bulanan beserta posting jurnal `GT` lintas-app (`core/ExternalTransaction.CreateTransaction`) secara langsung tanpa maker-checker, tanpa penguncian baris (`FOR UPDATE`), tanpa filter cabang pada master/laporan, dan dengan `AutoApproval()` serta payload nominal depresiasi yang dipercaya langsung dari client.

## Keputusan

1. **O1 (a) — Proses Depresiasi via `otorisasi` (`ga_asset_depreciation`)**:
   - `POST /api/generalaffair/assets/depreciation` hanya menerima `{ year, branch_code? }` dan selalu meneruskan ke `otorisasi.save_and_submit` (`entity_type='ga_asset_depreciation'`, `module='generalaffair'`, HTTP `202`).
   - Maker: `GA` / `ADM` (`generalaffair.asset.depreciation:tambah`). Checker: `SPVGA` (`generalaffair.approval.asset:edit`, per keputusan K8 / ADR-0003 O2=A).
   - Tanpa bypass limit (`ga_asset_depreciation` tidak didaftarkan di `ENTITY_TRANSACTION_CODE` dan terdaftar di `_HOLD_GUARD_PROVIDERS` → `HOLD_GUARDED_ENTITIES`).
   - **Server-side Recalculation (B12)**: Jadwal dan nominal depresiasi dihitung ulang di server dari `personalia.depreciableasset` / `fixedasset` / `fixedassettype` / `glinterfacemember` baik saat submit maupun saat dispatcher mengeksekusi — nominal dari client diabaikan sepenuhnya.
   - **Jurnal GL `GT` (O7)**: Dispatcher menulis dalam satu `conn.transaction()` ke `personalia.{depreciationprocesslog, transaction, assettransaction, transactionitem, assettransactionitem}` dan `transaction.{transactionbatch, transaction, externaltransaction, transhistoryofchanges, transactionitem, journalblock, journal, journalitem}` dengan `accountinstance_id`, `isposted='T'`, `journalitemstatus='P'`, validasi tutup buku `accountingday` (`periode_status='A'`) & `accountingyear`, serta menyimpan `core_transactionid`.

2. **O2 (a) — Hybrid Master & Mutasi Aset (`ga_asset_mutation`)**:
   - `asset-types`, `POST /assets` (registrasi aset baru), dan `PUT /assets/{asset_id}` untuk metadata non-finansial dieksekusi langsung (+ `AuditWriter` metadata log).
   - `PUT /assets/{asset_id}` yang mengubah `init_value` atau menghapus aset (`status='2'`) diarahkan ke `otorisasi` (`entity_type='ga_asset_mutation'`, `save_and_submit`, HTTP `202`, `level_required=1`, tanpa bypass limit).

3. **Gate Approver Per-Entity (`generalaffair.approval.asset`, perluasan ADR-0002)**:
   - Daftarkan `ga_asset_depreciation` dan `ga_asset_mutation` di BFF `_ENTITY_APPROVER_MENU` → `generalaffair.approval.asset` dan di `web-vue/src/types/authorization.ts` (`ENTITY_APPROVER_MENU`).
   - Approver finance (`SPVACC`/`SPVKEU`) maupun `SPVADM` menerima `deny_entity_type` sehingga tidak dapat menyetujui submission aset; `SPVGA` menerima `allow_entity_type` sehingga hanya dapat menyetujui submission HR/GA (termasuk aset). Penegakan dilakukan di dalam transaksi `FOR UPDATE` pada `api-python`.

4. **Hold Guard & Kanonisasi ID (B6–B9, B13–B17)**:
   - `ga_asset_depreciation` dan `ga_asset_mutation` terdaftar di `_HOLD_GUARD_PROVIDERS`.
   - Hold guard mengkanonisasi `int(asset_id)` untuk `ga_asset_mutation` dan `(branch_code.strip().upper(), int(year))` untuk `ga_asset_depreciation`, mengunci baris target dengan `SELECT ... FOR UPDATE`, dan menolak `409` jika ada submission `PENDING`/`PROCESSING` yang aktif.
   - Snapshot `before` dari client tidak dipercaya: BFF membuang reserved keys (`before`, `asset_id`, `action`, `rows`, `summary`, dll.) dan renderer `GaAssetPayload.vue` memuat data aset terkini langsung dari endpoint detail server.

5. **Perbaikan Bug Legacy & Validasi GL (O4, O6)**:
   - `SetInitialValue`: jika hari `register_date > 15`, `next_depr_date` = tanggal 15 bulan berikutnya dan `last_depr_date = NULL`; tolak `is_depreciable='T'` bila `depreciation_months <= 0`.
   - Jenis Aset boleh disimpan tanpa GL lengkap (mis. Tanah non-depresiasi), tetapi proses depresiasi ditolak (`422`) bila `account_code` kosong / `'NA'` / tidak ada di `transaction.account` atau `transaction.accountinstance` cabang terkait.

## Konsekuensi

- Urutan deploy: `api-python` + `report-api` + `bff-api` + `web-vue` terlebih dahulu, kemudian `001_asset_depreciation_guards.sql`, `v_ga_fixed_asset.sql`, `seed-entity-config-ga-asset.sql`, dan `seed-menu-ga-fixed-asset.sql` pada DB portal `zakat` (`mziss_laz[_dev]` dan `isf_auth_zakat[_dev]`).
- `GA`/`ADM` mendapat `view, detail, tambah, edit` pada menu aset; `SPVGA` mendapat `view, detail` pada menu aset + `view, edit, detail` pada `generalaffair.approval.asset`; `QAC` ditambahkan akses `view` pada `generalaffair.report.asset-list`.
