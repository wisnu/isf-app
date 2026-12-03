# Migrasi DB Legacy → isf-app (Portal Wakaf)

**Tanggal analisis:** 2026-11-18
**Sumber:** `db/mziss_wakaf_2026-11-17_21.00.backup` (dump produksi legacy, nama DB asal `isocial_wakaf`, PostgreSQL **12.22**)
**Restore ke:** `mziss_wakaf_origin` @ localhost:5432 (PG 18.6) — 23 detik, 1 error wajar (`schema "public" already exists`)
**Pembanding (struktur isf-app):** `mziss_wakaf` (DB dev isf-app) + `isf_auth_wakaf`
**Skrip migrasi:** [`infra/db/legacy-migration/wakaf/`](../../../infra/db/legacy-migration/wakaf/) — lihat [README eksekusi](../../../infra/db/legacy-migration/README.md)
**Portal zakat (alur & alasan lengkap):** [`2026-11-18-001-legacy-db-migration-zakat`](../2026-11-18-001-legacy-db-migration-zakat/README.md)

---

## 1. Kesimpulan

1. **Jauh lebih kecil dari zakat.** Portal wakaf di isf-app belum memakai otorisasi
   (maker-checker), upload penghimpunan, ZIS rutin, maupun kolom tambahan zakat. Diff
   seluruhnya **aditif**: **1 schema** (`dwh`: 13 tabel kosong + 4 view laporan) dan
   **3 kolom audit** di `transaction.budgetowner`. Tidak ada jebakan data seperti
   `batchupload.authstatus` di zakat (kolom itu tidak ada di wakaf).
2. Diuji pada **PG 12.22** dan **PG 18.6**: migrasi < 1 detik, postcheck lolos, katalog
   hasil migrasi vs `mziss_wakaf` → **0 objek hilang/berlebih**; sisa 1 CHECK beda format
   *deparse* saja.
3. **Auth DB (`isf_auth_wakaf`) dibangun baru** dengan alur yang sama seperti zakat:
   77 user dari `enterprise.userapp` produksi (23 aktif → 23 password sementara).
   Login user produksi `YANITA` diuji end-to-end via BFF + api-python wakaf.
4. **Aplikasi wakaf sendiri belum siap go-live** — ditemukan saat uji login (§6), bukan
   masalah migrasi DB: api-python wakaf **gagal start** di HEAD, dan path BFF→api-python
   untuk master data tidak cocok.
5. **Data produksi wakaf = data dev.** Jumlah transaksi/jurnal/donatur identik dan
   transaksi terakhir **2026-02-02**, walau dump diambil 2026-11-17. Pastikan dengan
   bisnis: apakah legacy wakaf memang tidak dipakai sejak Februari, atau backup ini
   bukan dari server produksi yang aktif.

## 2. Ringkasan volume

| | `mziss_wakaf_origin` (produksi) | `mziss_wakaf` (dev isf-app) |
|---|---:|---:|
| Ukuran DB | 1.859 MB | 1.889 MB |
| `transaction.transaction` | 13.139 (s.d. 2026-02-02) | 13.139 |
| `transaction.journalitem` | 29.037 | 29.037 |
| `fund.donor` | 66.583 | 66.583 |
| `enterprise.userapp` | 77 (23 aktif) | 77 (26 aktif — ARIS/RAIS/REKA diaktifkan untuk uji) |

## 3. Diff struktur (`mziss_wakaf_origin` → `mziss_wakaf`)

Hasil `tools/compare_schema.py` ([ringkasan](artifacts/schema-diff-summary.txt), [detail JSON](artifacts/schema-diff.json)):

| Objek | Hanya di isf-app | Hanya di legacy | Berubah |
|---|---:|---:|---:|
| Schema | **1** (`dwh`) | 0 | – |
| Tabel | **13** (semua `dwh`, kosong) | 0 | – |
| Kolom (tabel yang sama) | **3** | 0 | 0 |
| Sequence | **12** | 0 | – |
| Constraint | **24** | 0 | 0 |
| Index | **15** | 0 | 0 |
| View | **4** | 0 | 0 |
| Extension / Function / Trigger / Type | 0 | 0 | 0 |

- **View `dwh`** (dipakai report-api wakaf, 5 laporan bersama): `v_journal_daily`,
  `v_general_transaction`, `v_cash_mutation`, `v_cash_summary_src`. Pada data produksi
  masing-masing berisi 26.317 / 816 / 25.744 / 12.999 baris.
- **Tabel `dwh`** (`dim_cabang`, `dim_donatur`, `*_monthly`, `etl_*`, …) kosong di dev dan
  tidak dibaca kode wakaf → dibuat kosong, tanpa data referensi (tidak ada `04_*.sql`).
- **Kolom** `transaction.budgetowner.tglubah / userpengubah / terminalubah` — dipakai
  modul Pemilik Anggaran (`finance/master/parameter`). Karena `tglubah DEFAULT
  CURRENT_TIMESTAMP`, 20 baris lama terisi **waktu migrasi** (bukan waktu ubah asli —
  legacy tidak menyimpannya).

## 4. Diff data (tabel kecil)

`tools/data_diff.py` ([JSON](artifacts/data-diff.json)):

| Tabel | Selisih | Tindakan |
|---|---|---|
| `enterprise.userapp` | ARIS, RAIS, REKA, ADM (dev mengaktifkan user uji) | **Produksi dipakai.** |
| `transaction.account` 410103, 410104 | produksi mengisi `fl_cpa_accountcode='310000'`, dev `NULL` | **Produksi dipakai** (lebih baru). Dev sebaiknya disamakan. |
| `enterprise.loginsession` | 1 baris sesi dev | Abaikan. |
| `transaction.balancesum*` (config Arus Kas/Perubahan Dana) | **identik** (md5) | Tidak perlu seed. **Jangan** jalankan `balancesum-config-wakaf.sql`. |

## 5. Catatan yang perlu dilakukan untuk migrasi

### 5.1 Wajib — urutan go-live

- [ ] **Perbaiki aplikasi wakaf dulu** (§6) — tanpa itu login/master data tidak jalan, terlepas dari DB.
- [ ] Konfirmasi status legacy wakaf (transaksi terakhir 2026-02-02, §1.5) → ambil **backup final** saat cut-over.
- [ ] Restore `--no-owner --no-acl` sebagai role aplikasi (atau `90_grants_optional.sql -v app_role=…`).
- [ ] `wakaf/run_migration.sh <db> --dry-run` → `wakaf/run_migration.sh <db>`.
- [ ] `createdb` auth DB → `wakaf/run_auth_migration.sh init <business_db> <auth_db> --out <csv>`;
      bagikan password sementara lewat jalur aman lalu **hapus CSV**.
- [ ] **Jangan start bff-api wakaf sebelum init auth selesai** (users kosong → seed `ADMIN/admin123`).
- [ ] Arahkan `DATABASE_URL_WAKAF`, `DWH_DATABASE_URL_WAKAF`, `ISF_AUTH_DATABASE_URL_WAKAF`; restart service.
- [ ] Menjelang cut-over: `wakaf/run_auth_migration.sh sync-users …`.
- [ ] Smoke test: login, 5 laporan (Jurnal Harian, List Transaksi Umum, Kas/Bank Harian, Rekapitulasi, Saldo Bulanan), Pemilik Anggaran.

### 5.2 Temuan user/RBAC (auth)

- [ ] `YASIN`: `status_profil='A'` tapi `kunci_akses='T'` di legacy → di isf-app tetap **aktif**. Nonaktifkan manual bila memang terkunci.
- [ ] Peran **`SPVDM`** (dipegang user aktif) belum punya `role_menu_permission` di `isf_auth_wakaf`.
- [ ] Menu wakaf baru **18** (`isf_auth_wakaf`); BFF wakaf memakai 11 `menu_key` yang **tidak ada** di tabel menu
      (`appadmin.branch.*`, `appadmin.roles*`, `appadmin.users.create/edit`, `dashboard.keuangan/penghimpunan/penyaluran`)
      → endpoint tersebut selalu `MENU_FORBIDDEN`. Sinkronkan seed menu wakaf sebelum go-live.

## 6. Temuan aplikasi wakaf (di luar migrasi DB)

| # | Temuan | Dampak | Status |
|---|---|---|---|
| 1 | `apps_wakaf/bff-api/app/main.py` tidak menyetel `app.state.audit` (hilang di refactor `9d52278`) | **Semua login 500** (`'State' object has no attribute 'audit'`) | **Diperbaiki** — mirror dari zakat (`AuditWriter()`) |
| 2 | `apps_wakaf/api-python/app/modules/appadmin/router.py` mengimpor `appadmin.branch/role/user` yang belum di-mirror dari zakat | **api-python wakaf tidak bisa start** (`ModuleNotFoundError`) → login 503 | **Belum** — perlu mirror modul atau hapus include |
| 3 | BFF wakaf memanggil `/api/parameter/...`, `/api/coa/...`; api-python wakaf melayani `/finance/master/parameter/...`, `/finance/master/coa/...` | Pemilik Anggaran & COA **404** | **Belum** |

Uji login (§7) memakai salinan api-python di scratchpad dengan include #2 dinonaktifkan; repo tidak diubah untuk #2/#3.

## 7. Bukti uji

| Uji | Hasil |
|---|---|
| Dry-run `mziss_wakaf_origin` (PG18) | PREFLIGHT OK, POSTCHECK OK, ROLLBACK |
| Migrasi penuh `mziss_wakaf_migtest` (PG18) | OK < 1 detik; rerun ditolak preflight |
| `compare_schema` hasil migrasi vs `mziss_wakaf` | 0 selisih (1 CHECK beda format deparse) |
| Migrasi business + auth di **PG 12.22** (container sementara) | OK |
| Guard portal: skrip zakat ke DB wakaf / skrip wakaf ke DB zakat (business & auth) | Ditolak (pembeda: nama akun 410103) |
| Auth init `isf_auth_wakaf_migtest` | 77 user (23 aktif, 54 nonaktif), 23 password, postcheck OK |
| `sync-users` ulang | 0 password baru (idempoten) |
| `bcrypt.checkpw` CSV vs DB | 23/23 OK |
| `compare_schema` auth vs `isf_auth_wakaf` | 0 selisih (1 CHECK beda format deparse) |
| Login `YANITA` via BFF wakaf (setelah fix #1, api-python dgn workaround #2) | 200; peran ACC/KEU/PHP/SPVACC/SPVDIST/SPVKEU, cabang 001 `single`, 16 menu |
| `ADMIN/admin123`, password salah | 401 |
| api-python Pemilik Anggaran detail (kolom audit baru) & COA | 200 |

DB uji yang ditinggalkan: `mziss_wakaf_migtest`, `isf_auth_wakaf_migtest`
(bila tidak dipakai: `dropdb -h localhost -U transaction mziss_wakaf_migtest` dan `… isf_auth_wakaf_migtest`).
