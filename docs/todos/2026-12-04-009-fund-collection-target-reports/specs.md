# Specs — Target Penghimpunan + 8 Laporan Penghimpunan (zakat)

Status: ANALISIS (belum ada kode). Sumber fakta: `MIGRATION_ANALYSIS.md` (folder ini).
Portal: **zakat** saja. Business DB dev `mziss_laz_dev`.

## 1. Yang sudah ada & bisa dipakai ulang (jangan duplikasi)

| Aset | Lokasi | Pakai untuk |
|---|---|---|
| Domain `fundraising` (menu, routes, 6 menu key) | `web-vue/src/modules/fundraising/{menu,routes}.ts`, `shared/constants/menu-keys.ts` (baris 103–109) | Tambah grup/ item baru; group "Kegiatan" & "Laporan" sudah ada |
| BFF fundraising (donors, bsz, export, donation_confirm) | `bff-api/app/modules/fundraising/` | Folder untuk `reports.py` & `collection_target.py` |
| Pola BFF laporan lengkap | `bff-api/app/modules/distribution/reports.py` (`_resolve_branch`, `require_menu`, `get_report_api`, `stream_report_export`) | Template BFF 8 laporan |
| Pola report-api laporan (JSON paged + `export.xlsx`, `CAP=50_000`, 422 `REPORT_TOO_LARGE`, `fetch_*_dwh`) | `report-api/app/modules/distribution/{router,service,export}.py` | Template router/service/export; sanitasi `app/shared/xlsx.py:safe_cell` |
| Report-api main (`include_router(..., prefix="/api")`) | `report-api/app/main.py` | Daftarkan router `fundraising` baru |
| Maker-checker generik | `api-python/.../finance/monitoring/authorization/service.py:_register_defaults()`; BFF `_ENTITY_MENU` di `bff-api/.../finance/monitoring.py`; `otorisasi.entity_config` | Entity baru `collection_target` (contoh serupa: `budget_owner` → `finance/master/parameter/service.py:create_from_payload`) |
| UI otorisasi payload renderer | `web-vue/.../finance/components/authorization/payload/` | Tambah renderer `collection_target` |
| Tabel HC (upload ZIS-HC sudah ada) | `api-python/.../finance/upload/hc_zis/commit.py` (tulis `transaction.humancapitalbatch*`) | Laporan HC hanya MEMBACA tabel ini — tanpa migrasi |
| Dropdown batch HC | `api-python/.../fundraising/export_service.py:list_hc_batches` + BFF `/api/fundraising/export-penghimpunan-website/hc-batches` (gate menu export, bukan laporan) | Logika query dipakai ulang; endpoint lookup BARU di bawah menu laporan HC |
| View DWH HC total | `dwh.v_export_penghimpunan_hc_batch` | TIDAK cukup (hanya total) — buat `dwh.v_hc_batch_item` |
| View DWH penghimpunan | `dwh.v_collection` (per akun keuangan, tanpa product_id) | Referensi pola; tidak cukup untuk target/realisasi per produk |
| Lookup marketer di donor | `api-python/.../fundraising/donors/router.py` `GET /lookup/marketers` | Referensi untuk grup 008 |
| Halaman laporan fundraising (contoh) | `fundraising/views/reports/ExportPenghimpunanHcBatchPage.vue` | Pola halaman: filter → unduh; **laporan baru wajib ada preview + tombol Tampilkan** |
| Komponen shared | `DateField`, `SearchSelect`, `TablePagination`, `Alert`, `Button`, `Card` | Semua form/ filter |

Catatan arsitektur: export fundraising yang ada (`export-penghimpunan-website`) berjalan BFF → **api-python**, bukan report-api. Laporan baru mengikuti
aturan CLAUDE.md (pola 5-step: DWH view → report-api → BFF → FE → seed), jadi lewat **report-api**. Tidak diubah yang lama.

## 2. Arsitektur target

```mermaid
flowchart LR
  subgraph FE[web-vue :5173 — modules/fundraising]
    T[TargetPenghimpunan List/Detail]
    R[8 halaman Laporan - tombol Tampilkan]
  end
  subgraph BFF[bff-api :7000 — modules/fundraising]
    BT[collection_target.py]
    BR[reports.py - require_menu + _resolve_branch]
  end
  subgraph API[api-python :8000]
    AT[collection_target service GET periods/detail]
    OT[otorisasi save-and-submit + dispatcher collection_target]
  end
  subgraph REP[report-api :8010]
    RR[fundraising/report router+service+export]
  end
  DB[(mziss_laz: fund.colltarget/colltargetperiod)]
  DWH[(dwh.v_fund_* / v_hc_*)]
  T --> BT --> AT --> DB
  T -- submit --> BT --> OT --> DB
  R --> BR --> RR --> DWH
```

```mermaid
sequenceDiagram
  participant U as Inputer (ADM)
  participant FE as web-vue
  participant BFF as bff-api
  participant AP as api-python
  participant S as SPVADM (checker)
  U->>FE: ubah target per produk (>=0)
  FE->>BFF: POST save-and-submit {entity_type:'collection_target', payload}
  BFF->>AP: + inputer_id dari session (bukan dari body)
  AP-->>BFF: submission PENDING
  S->>BFF: approve (finance.monitoring.authorization)
  BFF->>AP: PROCESSING -> dispatcher
  AP->>AP: upsert colltarget (period,product); colltargetperiod.periodamount = SUM
  AP-->>S: AUTHORIZED
```

## 3. Menu key (daftarkan di `shared/constants/menu-keys.ts` → MENU_KEYS; naming English, rule 11)

| menu_key | Label | Route | Group sidebar | Aksi/role |
|---|---|---|---|---|
| `fundraising.target.collection` | Target Penghimpunan | `/fundraising/targets/collection` (+ `/:periodId`) | Kegiatan | view: ADM,PHP,SPVPHP,SPVADM · edit: ADM |
| `fundraising.report.donor-data` | Laporan Data Donatur | `/fundraising/report/donor-data` | Laporan | view: ADM,PHP,SPVPHP |
| `fundraising.report.top-donor` | Laporan Top Donatur | `/fundraising/report/top-donor` | Laporan | idem |
| `fundraising.report.donor-transaction` | Laporan Transaksi Per Donatur | `/fundraising/report/donor-transaction` | Laporan | idem |
| `fundraising.report.collection-target` | Laporan Target Penghimpunan | `/fundraising/report/collection-target` | Laporan | idem* |
| `fundraising.report.hc-upload` | Laporan Upload Data Human Capital | `/fundraising/report/hc-upload` | Laporan | idem* |
| `fundraising.report.hc-recap` | Laporan Rekap Data Human Capital | `/fundraising/report/hc-recap` | Laporan | idem* |
| `fundraising.report.marketer-data` | Laporan Data ZIS Account Manager | `/fundraising/report/marketer-data` | Laporan | idem (seed setelah 008) |
| `fundraising.report.marketer-target` | Laporan Target ZIS Account Manager | `/fundraising/report/marketer-target` | Laporan | idem* (setelah 008) |

\* AllowedGroups kosong di legacy → diasumsikan warisan parent "Laporan" (ADM;PHP;SPVPHP). Konfirmasi (SUMMARY #6).
Menu key lama (`export-penghimpunan-website-*`, Indonesia) dibiarkan; yang baru English. Rute view: `modules/fundraising/views/target/…`, `views/reports/…`.

Entity otorisasi baru: `entity_type='collection_target'` (kunci English baru; tidak bentrok dengan entity FROZEN) → `_ENTITY_MENU['collection_target']='fundraising.target.collection'`.
SPVADM approve lewat `finance.monitoring.authorization` (aksi `edit`) — pastikan seed role SPVADM punya.

## 4. Kontrak endpoint

Respons ikut bentuk bff-api: `{data, meta}` / `{data, pagination, meta}` / `{error:{code,message,details}, meta}`. Tanggal ISO `YYYY-MM-DD`; JSON English snake_case. Alias kolom legacy di SELECT.

### 4.1 Target Penghimpunan (api-python → BFF `/api/fundraising/collection-targets`)

| Method | Path | Menu/aksi | Keterangan |
|---|---|---|---|
| GET | `/periods` | view | `[{period_id, period_year, period_code, total_target}]` urut `period_code` (`colltargetperiod`) |
| GET | `/periods/{period_id}` | view | `{period_id, period_year, total_target, items:[{product_id, product_name, target_amount}]}`; `product.producttype IN ('C','Z') AND isdetail='T'` LEFT JOIN `colltarget c ON c.productid=p.productid AND c.periodid=$1`; NULL→0. 404 `NOT_FOUND` bila periode tak ada |
| POST | `/api/finance/monitoring/authorization/save-and-submit/` | edit (sub-key) | body `{entity_type:'collection_target', payload:{action:'edit', period_id, period_year, items:[{product_id, target_amount}]}}`; validator: `target_amount >= 0`, periode ada, `product_id` unik & produk C/Z detail, items tidak kosong; tolak bila sudah ada submission PENDING/PROCESSING untuk `period_id` sama (usulan; legacy tidak cek) → 422 `VALIDATION_ERROR` |

Dispatcher `collection_target_service.create_from_payload(payload, ctx)`: dalam satu transaksi asyncpg: untuk tiap item upsert `fund.colltarget (targetid, productid, periodid, targetamount)` (UPDATE bila ada; INSERT dengan `targetid` dari sequence baru), lalu `UPDATE fund.colltargetperiod SET periodamount = SUM(items)`; idempoten. Tanpa jurnal. Tidak ada endpoint DELETE/PUT langsung (hanya via otorisasi).
Peran: BFF cek `require_menu('fundraising.target.collection', action='edit')` saat submit; `view` untuk GET.

### 4.2 Laporan (report-api `/api/fundraising/report/...`; BFF prefix sama, `require_menu` + `_resolve_branch`)

Semua: `GET <path>` (JSON, `page`/`page_size` default 1/25 maks 200, hasil `{rows, total, summary?}`) dan `GET <path>/export.xlsx` (cek CAP; `Content-Disposition` dari BFF/report-api). Parameter `branch` hanya dari BFF (hasil `_resolve_branch`); user `single` terkunci. **Tidak auto-load** — FE memanggil hanya saat "Tampilkan".

| # | Path | Query | DWH view | Kolom (JSON snake_case) | Sheet xlsx |
|---|---|---|---|---|---|
| B1 | `/donor-data` | `donor_type` (I\|C, opsional), `join_date_from`, `join_date_to` (opsional pasangan) | `dwh.v_fund_donor` | donor_no, donor_type, work_identity_number, donor_name, address_street, address_kelurahan, address_kecamatan, address_city, phone_number, mobile_phone, fax, email, gender, join_date, marital_state, birth_place, birth_date, npwp, npwz, donor_group, status, is_internal_employee, work_area_initial_name, work_area_name, work_unit, work_business_area, work_position, field_of_work_name, economic_sector, corporate_name, job_position, office_address, office_kelurahan, office_kecamatan, office_city, office_phone_number (36) + `donor_id <> DEF_DONOR`, order donor_name | `DataDonatur`; header "JENIS DONATUR", "TANGGAL BERGABUNG" |
| B2 | `/top-donor` | `date_from`, `date_to` (wajib, ≤) | `dwh.v_fund_donor_transaction` (GROUP BY) | rank, donor_no, donor_name, donor_type, work_identity_number, total_donation; order total desc; exclude `is_default_donor` | `Detail` |
| B3 | `/donor-transaction` | `date_from`, `date_to` (wajib, ≤), `donor_id` (opsional; kosong = semua) | `dwh.v_fund_donor_transaction` | donor_no, donor_name, work_identity_number, transaction_date, amount, account_name, donor_kind (`Rutin`/`Non Rutin` ← donorgroup R), + summary total_routine/total_non_routine/total | `Detail` + `Rekap` (per donor) |
| B4 | `/collection-target` | `year` (wajib) → periode `periodvalue=year`; 404/422 bila tak ada: "Belum ada data target penghimpunan untuk tahun {year}" | `dwh.v_fund_collection_target` ⟕ `dwh.v_fund_collection_by_product` | product_name, target_amount, realization_amount, (opsional percent) + total | `Target` |
| B5 | `/hc-upload` | `batch_id` (wajib) | `dwh.v_hc_batch_item`, `dwh.v_hc_passed_report` | sheet DataDonasi (donor_no, employee_number, donor_name, amount_zakat, amount_infaq, amount_anak_asuh, amount_anak_yatim, amount_wakaf, amount_qurban + total), DonaturBaru, DonaturResign, DonaturBelumSI (donor_no, work_identity_number, donor_name, commitment_* ×6) | 4 sheet; JSON preview = `{donation_rows, new_donors, resigned_donors, not_yet_si}` (paged per tab) |
| B6 | `/hc-recap` | `date_from`, `date_to` (wajib, ≤) | `dwh.v_hc_batch_item` | donor_no, employee_number, donor_name, amount_* ×6 (SUM per donor) + total; `batch_date >= from AND < to+1 day` | `DataDonasi` |
| B7 | `/marketer-data` | `marketer_type` (I\|E) (+ join_date_from/to bila KEPUTUSAN #7 = diterapkan) | `fund.marketer` / view marketer (008) | marketer_code, marketer_name, marketer_address | `DataMarketer` |
| B8 | `/marketer-target` | `year` (wajib) | `dwh.v_fund_marketer_target` | marketer_name, marketer_type_label (Internal/Eksternal), target_amount, realization_amount + total; order type desc, name asc | `Target` |

Lookup (di bawah menu laporan terkait, ringan, `limit 20`, min 2 karakter): `GET /lookup/donors?q=` (B3, dari `dwh.v_fund_donor`, ter-scope cabang), `GET /lookup/hc-batches` (B5; `batch_id`, `batch_period_desc`, `batch_date`, urut `batch_date` desc).

Kode error umum: `UNAUTHORIZED`, `MENU_DENIED`, `BRANCH_DENIED`, `VALIDATION_ERROR` (422), `REPORT_TOO_LARGE` (422), `DB_UNAVAILABLE` (503), `NOT_FOUND`.

## 5. Spesifikasi DWH view (db-migrator; `infra/db/migrations/dwh/`, `CAST(x AS type)` bukan `::`)

Detail kolom di `MIGRATION_ANALYSIS.md` → HANDOFF nuwis-db-migrator. Prinsip:
- `branch_code` ada di setiap view untuk scoping. Donor: `fund.donor.branchcode`. Transaksi donor: cabang donor (legacy B2 memakai `d.branchcode`), bukan `ti.branchcode`.
- `v_fund_donor_transaction`: `accounttransactionitem a JOIN transactionitem ti JOIN transaction t JOIN fund.donor d LEFT JOIN individualdonor LEFT JOIN financialaccount` WHERE `a.accounttitype='D' AND a.donorid IS NOT NULL`; kolom `amount` = `ti.amount` (mentah, paritas legacy) dan `signed_amount` (D → −amount).
- `v_fund_collection_target`: `product p (C/Z, isdetail 'T') CROSS JOIN colltargetperiod per LEFT JOIN colltarget c ON c.productid=p.productid AND c.periodid=per.periodid` → perbaiki bug LEFT JOIN legacy.
- `v_fund_collection_by_product`: `ati(D) → productaccount → product`, `year = extract(year from t.actualdate)`.
- `v_hc_passed_report`: komitmen per akun lewat `LEFT JOIN fund.donorcommitment` dengan `accountno IN ('BANK0001','BANK0003','BANK0005','BANK0006','BANK0009','BANK0017')` (pivot; jangan subselect berulang per baris — 350 rb baris).
- Index pendukung bila EXPLAIN lambat: `humancapitalbatchitem(batchid)`, `humancapitalbatch(transactiondate)`, `accounttransactionitem(donorid)`.

## 6. Frontend (web-vue, hanya ringkas — builder baca skill `vue-primevue-zakat-ui`)

- Target: `views/target/CollectionTargetListPage.vue` (daftar periode, `TablePagination` di atas, tombol Ubah [v-if edit] / Lihat), `CollectionTargetDetailPage.vue` (tabel produk; mode view read-only; mode edit input Currency inline ≥0, tombol "Ajukan" → toast "Diajukan, menunggu otorisasi" + loading/finally). Tampilkan `total_target` terhitung live.
- Laporan: satu halaman per laporan di `views/reports/`; komposabel `useFundraisingReport` bersama (loading, error toast, `rows`, `exportXlsx` via `blob()` dari `shared/api/client.ts`); empty-state "Pilih filter lalu klik Tampilkan"; Export disabled sampai data ada; `dmy()` untuk tanggal; `DateField` untuk semua tanggal; `SearchSelect` untuk donor & batch HC.
- Renderer payload otorisasi `collection_target` di `finance/components/authorization/payload/`.
- Sidebar: tambahkan item "Target Penghimpunan" di grup `kegiatan`, 8 item di grup `laporan` pada `fundraising/menu.ts`; routes + `meta.menu_key`.

## 7. Keamanan (wajib)

- Setiap endpoint BFF: `require_menu(<key>)` + `_resolve_branch` (kecuali Target yang global — lihat Keputusan #8) + `current_user_id_or_401`; report-api hanya menerima `branch` dari BFF (internal auth token sudah terpasang).
- Query: bind param saja; allowlist `donor_type`, `marketer_type`; validasi `date_from <= date_to`; `year` 2000–2100.
- xlsx: semua nilai string lewat `safe_cell` (donor_name, address, email dll.).
- PII (alamat, HP, NPWP/NPWZ, tgl lahir, NIP): jangan di-log; audit_log hanya berisi nama laporan + filter non-PII.
- Maker-checker target: `inputer_id` dari session; tidak ada limit nominal di legacy → catat sebagai "tidak ada limit" (entity tanpa `ENTITY_TRANSACTION_CODE`); checker ≠ maker dijaga framework otorisasi.
- Tidak ada DELETE; sub-key `edit` hanya ADM.
