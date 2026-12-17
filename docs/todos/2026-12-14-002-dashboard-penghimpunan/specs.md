# Specs: Dashboard Penghimpunan
**Portal**: zakat (wakaf tidak punya domain fundraising — tidak ada mirror)
**Domain**: `fundraising` (halaman `/fundraising`) + `finance` (halaman `/dashboard/collection`) — satu set komponen widget, dua halaman
**Tipe**: Report-like dashboard (read-only, tanpa tulis DB)
**Legacy Ref**: — (fitur baru, bukan migrasi)
**Tanggal**: 2026-12-14

## Tujuan

Dashboard eksekutif penghimpunan ZIS: seberapa besar realisasi bulan ini, apakah on-track terhadap target tahunan,
dari siapa & dana apa, dan pekerjaan apa yang masih mengantre. Semua angka dihitung **server** dari DWH, tanpa mock.

## Cakupan MVP (disetujui user)

Filter: **periode** (bulan + tahun) + **cabang** (cabang hanya bisa dipilih user `branch_access='all'`).

| # | Widget | Isi |
|---|---|---|
| 1 | KPI | realisasi bulan terpilih + % vs bulan sebelumnya · % capaian target tahunan · jumlah transaksi + donatur unik + rata-rata donasi · donatur baru |
| 1b | Antrean kerja | pending otorisasi penghimpunan · batch upload belum/gagal diproses · konfirmasi donasi belum diproses — masing-masing dengan link ke halaman terkait (digate menu) |
| 2 | Tren 12 bulan | bar realisasi + line target (12 bulan berakhir di periode terpilih) |
| 3 | Komposisi per dana | `fund_entity` (1 Zakat, 2 Infaq, 3 Wakaf, 4 Amil, 5 Non Halal) — donut + legenda |
| 4 | Top 10 donatur | periode terpilih + flag baru / naik / turun vs bulan sebelumnya |

### Backlog fase 2 (OUT OF SCOPE MVP — jangan dibangun sekarang)
Per produk vs target (`dwh.v_fund_collection_by_product`) · per channel (`channel_code`) · retensi donatur at-risk · heatmap harian ·
leaderboard cabang · account manager / marketer (`v_fund_marketer_target` kosong di dev) · proyeksi run-rate · kanban status ·
alert anomali · target per cabang (saat ini target global) · batch HC (lihat K5).

## Keputusan Desain — **DIKONFIRMASI USER 2026-12-14** (D1–D8 + K5 sesuai usulan)

| ID | Keputusan (usulan) | Alasan / alternatif |
|---|---|---|
| **D1** Lokasi | Widget baru dipasang di dashboard modul Penghimpunan `/fundraising` **di bawah KPI hitungan-record existing** (`ModuleDashboard` tidak diubah). `DashboardCollectionView` (`/dashboard/collection`, `dashboard.collection`) **di-rewire** ke endpoint yang sama → data mock dihapus. Satu set komponen di `src/shared/components/collection-dashboard/` dipakai dua halaman. | Alternatif: hanya `/fundraising`, biarkan mock — ditolak (mock menyesatkan). Komponen di `shared/` (bukan `modules/fundraising/`) agar `finance` tidak meng-import lintas-modul. |
| **D2** Menu key | **Pakai `dashboard.collection` (sudah ada), tanpa key baru.** Gate semua endpoint BFF dengan `require_menu('dashboard.collection', action='view')`; widget di `/fundraising` di-`v-if auth.hasMenu('dashboard.collection')`. | Key sudah terdaftar di `menu-keys.ts:6`, route `routes.ts:36-39`, sidebar finance, dan `role_menu_permission` dev: **ADM, PHP, QAC, SPVACC, SPVADM, SPVKEU, SPVPHP** (view/detail/tambah/edit) — mencakup role fundraising (PHP/SPVPHP). **Tidak perlu seed baru.** Route `/fundraising` tetap tanpa `menu_key` (halaman awal modul; KPI lama digate per-item) — widget baru yang digate, bukan route-nya. Alternatif `fundraising.dashboard` baru: butuh seed + role_menu ulang + logout-login; tak ada manfaat karena set role identik. |
| **D3** Definisi realisasi | `authstatus = 'T'` saja, `amount` bertanda (mutasi `C` = +, `D` = −, mengikuti `dwh.v_collection`; mis. retur/koreksi mengurangi). | Konsisten dengan Laporan Penghimpunan. ⚠ Lihat K4 (jalur HC-ZIS menulis `'A'`). |
| **D4** Donatur anonim | Donatur default `DEF_DONOR` (Hamba Allah, `donor_id=1`, `v_fund_donor.is_default_donor`) **dikecualikan** dari donatur unik, donatur baru, dan Top 10; tetap dihitung di realisasi/transaksi/komposisi. | Dev Okt-2026: id 1 = 3.010 baris / Rp 257,9 jt — akan mendominasi Top 10 & menggelembungkan "donatur unik". |
| **D5** Target bulanan | Target hanya **tahunan & global** (`fund.colltarget` per periode×produk; tak ada target bulanan/cabang). Garis target tren = `target tahunan ÷ 12` (datar), diberi label "Target rata-rata bulanan". Capaian = **realisasi YTD (1 Jan s.d. akhir bulan terpilih) ÷ target tahunan**. | Alternatif: tampilkan hanya YTD vs tahunan tanpa garis bulanan. Usulan di atas lebih informatif; user pilih. |
| **D6** Target untuk single-branch / filter cabang | Target global **tidak dapat dibandingkan** dengan realisasi satu cabang → bila cabang efektif ≠ semua cabang, `target.available=false` dan garis target tren `null`; UI menyembunyikan kartu capaian dan menampilkan catatan "Target bersifat global (seluruh cabang)". | Hindari angka capaian menyesatkan (mis. 5%) untuk user single-branch. Dev: target Rp 0 untuk 2026 → `available=false`, UI "Target belum diatur". |
| **D7** Nama donatur di Top 10 | Endpoint `top-donors` **juga** mewajibkan menu `fundraising.report.top-donor` (view); user tanpa menu itu tidak melihat widget (403 → widget disembunyikan, bukan error). | `dashboard.collection` dipegang QAC/SPVACC/SPVKEU yang belum tentu boleh melihat nama donatur. Alternatif: topeng nama — ditolak (kompleks). |
| **D8** Antrean per sumber | Tiap sumber antrean hanya dihitung & ditampilkan bila user punya menu sumbernya: otorisasi → `finance.monitoring.authorization`; batch → `finance.upload.collection.approve`; konfirmasi donasi → `fundraising.donation.confirm`. Sumber tanpa hak → `null` (kartu disembunyikan). Penentuan hak di **BFF** (bukan klien). | Role PHP punya konfirmasi donasi tapi tidak otorisasi/batch; SPVKEU sebaliknya. |

## Klarifikasi Data (hasil cek `mziss_laz_dev`, read-only)

- **K1 Grain**: `dwh.v_collection` = 1 baris per `accounttransactionitem` (kredit `accounttitype='D'`). "Jumlah transaksi" = `COUNT(DISTINCT transactionno)`, bukan `COUNT(*)`. Kolom: `actualdate` (timestamp), `branch_code` (cabang transaksi), `fund_entity`, `donorid`, `transactionno`, `amount` (float8, bertanda), `authstatus`.
- **K2 Data dev**: hanya `authstatus='T'`, hanya cabang `001`, `actualdate` s.d. **2026-10-31** (Nov–Des 2026 kosong). E2E dev **wajib** memakai `month=10&year=2026`; default periode (bulan berjalan = Des 2026) akan menghasilkan 0 — itu valid.
- **K3 Target**: `dwh.v_fund_collection_target` (`period_year`, `target_amount`, `branch_code` NULL). Dev: periode 2013 & 2026, semua target 0.
- **K4 Risiko status `'A'`** — ✅ DIPERBAIKI 2026-12-17 (commit.py kini `'T'`; lihat plan.md): `finance/upload/hc_zis/commit.py:205` meng-INSERT `transaction.authstatus='A'` (bukan `'T'`). Dev hanya berisi `F`/`T`, sehingga belum terbukti ada jalur yang menetapkan `'A'`→`'T'`. **Builder/validator wajib memverifikasi** (grep commit/approve HC-ZIS) bahwa transaksi HC akhirnya `'T'`; bila tidak, laporkan ke architect — jangan ubah filter diam-diam.
- **K5 "Batch HC belum diproses"**: `transaction.humancapitalbatch` **tidak punya kolom status** (hanya header) dan commit HC-ZIS langsung memposting transaksi. Satu-satunya antrean batch bertipe status adalah `transaction.batchupload` (`batchuploadtype` `'B'` = upload penghimpunan, `'M'` = upload ZIS multi-bank; `authstatus` `P`/`Q`/`F`/`A`). MVP memakai `batchupload` (B & M) — **batch HC dikeluarkan** (backlog). *Perlu konfirmasi user bila maksud "batch HC" = upload ZIS rutin.*
- **K6 Otorisasi**: `otorisasi.entity_config` mengenal `penghimpunan` dan `upload_penghimpunan` (menu `finance.monitoring.authorization`). Dev: belum ada submission keduanya (angka antrean 0 wajar).
- **K7 Konfirmasi donasi**: "belum diproses" = `transaction.transaction.authstatus='F'` yang punya item kredit bernilai donor (predikat identik daftar `donation_confirm_service.py` ~baris 95–140 / hapus baris 189–229). Dev: 0.
- **K8 Cabang**: dev hanya cabang `001`; `v_fund_donor.branch_code` = cabang **donor**, `v_collection.branch_code` = cabang **transaksi** (berbeda). Aturan filter cabang di bawah.

## Alur Data

```mermaid
sequenceDiagram
  actor U as User
  participant V as Vue (CollectionDashboard widgets)
  participant B as BFF (bff-api :7000)
  participant R as report-api (:8010)
  participant D as mziss_laz (dwh.* + otorisasi + transaction)
  U->>V: buka /fundraising atau /dashboard/collection (mount) / ubah periode & cabang
  par 5 widget independen (useFetch masing-masing)
    V->>B: GET /api/fundraising/dashboard/{kpis|trend|composition|top-donors|queue}?month&year[&branch]
    B->>B: require_menu(dashboard.collection) (+menu tambahan) · resolve cabang dari session · hak per sumber (queue)
    B->>R: GET /api/fundraising/dashboard/... (branch efektif dari session, X-Internal-Token)
    R->>D: 1–2 query agregat terparameter
    D-->>R: baris agregat
    R-->>B: { data }
    B-->>V: JSON apa adanya
  end
  V-->>U: kartu KPI · tren · donut · tabel Top 10 · antrean
```

## Endpoint API

Semua `GET`, read-only, envelope `{ data, meta }` (BFF), JSON **English snake_case**, nominal dikirim sebagai angka (float, 2 desimal).
Query umum (BFF → klien):

| Param | Tipe | Aturan |
|---|---|---|
| `month` | int 1–12 | opsional; default = bulan berjalan (dievaluasi per request, pola `resolve_period` finance dashboard) |
| `year` | int 1900–2999 | opsional; default tahun berjalan |
| `branch` | `^[A-Za-z0-9]{1,20}$` atau `ALL` | opsional; lihat §Cabang |

### BFF — `apps_zakat/bff-api/app/modules/fundraising/dashboard.py`
`router = APIRouter(prefix='/api/fundraising/dashboard', tags=['fundraising-dashboard'])`; daftarkan di `bff-api/app/main.py` (impor + `include_router` dekat modul fundraising lain).

| Endpoint BFF | Gate menu (`action='view'`) | Report-api |
|---|---|---|
| `GET /api/fundraising/dashboard/kpis` | `dashboard.collection` | `/api/fundraising/dashboard/kpis` |
| `GET /api/fundraising/dashboard/trend` | `dashboard.collection` | `/api/fundraising/dashboard/trend` |
| `GET /api/fundraising/dashboard/composition` | `dashboard.collection` | `/api/fundraising/dashboard/composition` |
| `GET /api/fundraising/dashboard/top-donors` | `dashboard.collection` **dan** `fundraising.report.top-donor` (D7) | `/api/fundraising/dashboard/top-donors` |
| `GET /api/fundraising/dashboard/queue` | `dashboard.collection`; BFF menurunkan flag per sumber dari `has_menu` (D8) | `/api/fundraising/dashboard/queue?include_submissions&include_batches&include_donation_confirm` |

Pola BFF: ikuti `finance/dashboard.py` (`current_user_id_or_401`, `_proxy_report` dengan penanganan timeout 504 / `UPSTREAM_ERROR` 502 / non-JSON) dan `fundraising/reports.py` (`_resolve_branch`). Param klien selain allowlist (`month`,`year`,`branch`) **dibuang**.

### Cabang (BFF → report-api param `branch`)
- `branch_access='single'`: `branch` = `primary_branch` **dipaksa**; param klien ≠ primary (dan bukan kosong/ALL) → 403 `BRANCH_DENIED`; tanpa primary → 403 `BRANCH_DENIED` (pola `fundraising/reports.py:_resolve_branch`).
- `branch_access='all'`: kosong/`ALL` → tidak kirim `branch` (semua cabang); selain itu validasi regex → 422 `VALIDATION_ERROR`; teruskan.
- Filter di report-api: `v_collection.branch_code = $n` (realisasi, tren, komposisi, top donor — cabang **transaksi**); donatur baru memakai `v_fund_donor.branch_code` (cabang **donor**, `join_date`). Perbedaan dicatat di docstring.
- Response menyertakan `branch` efektif (`null` = semua) agar FE menampilkan label dari keputusan server.

### report-api — `apps_zakat/report-api/app/modules/fundraising/dashboard/{__init__,router,service,schema}.py`
Router `APIRouter(prefix="/fundraising/dashboard", tags=["fundraising-dashboard"])`; daftar di `report-api/app/main.py` (dekat baris 66 `fundraising_router`, `prefix="/api"`). Endpoint internal (dilindungi `X-Internal-Token`, pola modul tetangga). `DB_UNAVAILABLE` → 503 (`_respond`), validasi → 422 `VALIDATION_ERROR`, 500 lewat `safe_error`. Semua SQL **terparameter asyncpg**, `CAST(x AS type)` (bukan `::`), nama kolom/tabel konstanta kode; klausa cabang via helper seperti `_branch_filter` di `finance/dashboard/service.py`.

Rentang tanggal periode: `period_start = date(year, month, 1)`, `period_end = period_start + 1 bulan` (eksklusif); `actualdate >= $start AND actualdate < $end` (sargable, tanpa fungsi pada kolom).

---

#### 1. `GET .../kpis?month&year[&branch]`
```json
{ "data": {
  "month": 10, "year": 2026, "branch": null,
  "realized": { "amount": 1031556272.28, "prev_amount": 1243722967.67, "delta_pct": -17.06 },
  "target": { "available": false, "year_target": 0.0, "ytd_realized": 47282129312.00, "achievement_pct": null },
  "transactions": { "count": 7322, "unique_donors": 2902, "average_amount": 140884.49 },
  "new_donors": { "count": 122 }
} }
```
Aturan: `delta_pct = round((amount − prev) / prev × 100, 2)`; `prev_amount = 0` → `null`. `average_amount = amount / count` (0 bila count 0). `target.available = (branch IS NULL AND year_target > 0)` (D6); `achievement_pct = round(ytd_realized / year_target × 100, 1)` (tanpa cap, boleh > 100). `unique_donors` = `COUNT(DISTINCT donorid)` dengan donor ≠ default (D4).

SQL sketsa (1 query agregat + 1 query target + 1 query donatur baru; boleh digabung `asyncio.gather`):
```sql
-- realisasi periode, periode lalu, YTD dalam satu scan (FILTER)
SELECT
  COALESCE(SUM(amount) FILTER (WHERE actualdate >= $1 AND actualdate < $2), 0)  AS realized,
  COALESCE(SUM(amount) FILTER (WHERE actualdate >= $3 AND actualdate < $1), 0)  AS prev_realized,   -- bulan lalu
  COALESCE(SUM(amount) FILTER (WHERE actualdate >= $4 AND actualdate < $2), 0)  AS ytd_realized,    -- 1 Jan tahun periode
  COUNT(DISTINCT transactionno) FILTER (WHERE actualdate >= $1 AND actualdate < $2) AS trx_count,
  COUNT(DISTINCT donorid) FILTER (WHERE actualdate >= $1 AND actualdate < $2
        AND donorid <> (SELECT CAST(p.nilai_parameter AS INTEGER) FROM transaction.parameterglobal p
                         WHERE p.kode_parameter = 'DEF_DONOR' LIMIT 1))        AS unique_donors
FROM dwh.v_collection
WHERE authstatus = 'T'
  AND actualdate >= LEAST($3, $4) AND actualdate < $2        -- batasi scan: min(awal bulan lalu, 1 Jan)
  [AND branch_code = $5];

-- target tahunan (global)
SELECT COALESCE(SUM(target_amount), 0) FROM dwh.v_fund_collection_target WHERE period_year = $1;

-- donatur baru (cabang DONOR)
SELECT COUNT(*) FROM dwh.v_fund_donor
WHERE NOT is_default_donor AND join_date >= $1 AND join_date < $2 [AND branch_code = $3];
```
Catatan: `donorid` default dikecualikan memakai `v_fund_donor.is_default_donor` via anti-join, atau subselect `DEF_DONOR` seperti view; pilih yang rencana eksekusinya lebih murah.
`join_date` dev berisi outlier (2917-01, 3013-12) → batas periode sudah mengeluarkan; jangan sentuh data.

**Angka verifikasi dev** (month=10&year=2026, semua cabang): realized **1.031.556.272,28** · prev (Sep) **1.243.722.967,67** · delta **−17,06 %** · YTD **47.282.129.312,00** · transaksi **7.322** · donatur unik **2.902** · rata-rata **140.884,49** · donatur baru **122** · `target.available=false` (target 0).

---

#### 2. `GET .../trend?month&year[&branch]`
12 titik, urut lama→baru, **berakhir di periode terpilih**; bulan tanpa data tetap hadir (`realized: 0`).
```json
{ "data": { "branch": null, "target_available": false, "points": [
  { "month": "2025-11", "realized": 0.0, "target": null },
  { "month": "2025-12", "realized": 6669263533.00, "target": null },
  { "month": "2026-10", "realized": 1031556272.28, "target": null } ] } }
```
`target` per titik = `year_target(tahun titik) ÷ 12` bila `target_available`, selain itu `null` (D5/D6). Target untuk dua tahun (bila rentang melintasi tahun) diambil sekaligus: `SELECT period_year, SUM(target_amount) ... WHERE period_year IN ($1,$2) GROUP BY 1`.
```sql
SELECT CAST(EXTRACT(YEAR FROM actualdate) AS INTEGER) AS y,
       CAST(EXTRACT(MONTH FROM actualdate) AS INTEGER) AS m,
       SUM(amount) AS realized
FROM dwh.v_collection
WHERE authstatus = 'T' AND actualdate >= $1 AND actualdate < $2   -- $1 = awal (periode − 11 bln), $2 = akhir periode (eksklusif)
  [AND branch_code = $3]
GROUP BY 1, 2;
```
Service mengisi 12 bucket (bulan kosong = 0) — bucket dihitung di Python, **bukan** `generate_series` di DB. **Dev**: Nov-2025…Okt-2026; Des-2025 = 6.669.263.533, Mar-2026 = 19.772.576.665, Okt-2026 = 1.031.556.272 (pembulatan ke rupiah).

---

#### 3. `GET .../composition?month&year[&branch]`
```json
{ "data": { "month": 10, "year": 2026, "branch": null, "total": 1031556272.28,
  "items": [
    { "fund_entity": 1, "label": "Zakat",     "amount": 283783129.00, "share_pct": 27.5 },
    { "fund_entity": 2, "label": "Infaq",     "amount": 745412594.00, "share_pct": 72.3 },
    { "fund_entity": 3, "label": "Wakaf",     "amount": 2334950.00,   "share_pct": 0.2 },
    { "fund_entity": 5, "label": "Non Halal", "amount": 25599.28,     "share_pct": 0.0 } ] } }
```
Hanya `fund_entity` yang punya baris pada periode; urut `fund_entity`; `share_pct = round(amount / total × 100, 1)` (0 bila total ≤ 0). Label dari peta konstanta kode (`eFundEntity` legacy: 1 Zakat, 2 Infaq, 3 Wakaf, 4 Amil, 5 Non Halal); `fund_entity` di luar peta → label `"Lainnya"`. Nilai bertanda negatif per dana dibiarkan apa adanya (jangan clamp).
```sql
SELECT fund_entity, SUM(amount) AS amount FROM dwh.v_collection
WHERE authstatus = 'T' AND actualdate >= $1 AND actualdate < $2 [AND branch_code = $3]
GROUP BY fund_entity ORDER BY fund_entity;
```
Σ `items.amount` harus = `kpis.realized.amount` (invarian E2E, toleransi 0,01).

---

#### 4. `GET .../top-donors?month&year[&branch]&limit=10`
`limit` 1–10 (default 10; >10 → 422). Donatur default dikecualikan (D4).
```json
{ "data": { "month": 10, "year": 2026, "branch": null, "items": [
  { "rank": 1, "donor_id": 239, "donor_name": "ITA TETRALASTWATI", "donor_type": "I",
    "amount": 74695618.00, "transaction_count": 1, "prev_amount": 0.0, "trend": "new" } ] } }
```
`trend` (tepat satu): `new` bila `v_fund_donor.join_date` jatuh di periode terpilih; selain itu `up` bila `amount > prev_amount`; `down` bila `amount < prev_amount`; `same` bila sama. (`prev_amount = 0` & bukan baru → `up`.) `prev_amount` = realisasi donatur yang sama di bulan sebelumnya (filter cabang sama). Urut `amount DESC, donor_id ASC`; hanya `amount > 0`.
```sql
WITH cur AS (
  SELECT donorid, SUM(amount) AS amount, COUNT(DISTINCT transactionno) AS trx_count
  FROM dwh.v_collection
  WHERE authstatus = 'T' AND actualdate >= $1 AND actualdate < $2 [AND branch_code = $3]
    AND donorid IS NOT NULL
  GROUP BY donorid
), top AS (
  SELECT c.* FROM cur c
  JOIN dwh.v_fund_donor d ON d.donor_id = c.donorid
  WHERE NOT d.is_default_donor AND c.amount > 0
  ORDER BY c.amount DESC, c.donorid ASC LIMIT $4
), prev AS (
  SELECT donorid, SUM(amount) AS prev_amount FROM dwh.v_collection
  WHERE authstatus = 'T' AND actualdate >= $5 AND actualdate < $1 [AND branch_code = $3]
    AND donorid IN (SELECT donorid FROM top)
  GROUP BY donorid
)
SELECT t.donorid AS donor_id, d.donor_name, d.donor_type, t.amount, t.trx_count,
       COALESCE(p.prev_amount, 0) AS prev_amount,
       (d.join_date >= $1 AND d.join_date < $2) AS is_new
FROM top t JOIN dwh.v_fund_donor d ON d.donor_id = t.donorid
LEFT JOIN prev p ON p.donorid = t.donorid
ORDER BY t.amount DESC, t.donorid ASC;
```
**Dev** Okt-2026 (semua cabang) Top 5: ITA TETRALASTWATI 74.695.618 · SRI MULYATI HARYANI… 60.000.000 · OMEGA WULAN WILAR… 55.378.698 · NUSA SATU INTI ARTHA 54.050.659 · MANDIRI UTAMA FINANCE 20.000.000 (rank 5–6 imbang 20 jt → urutan `donor_id ASC`: 21733 sebelum 21760 — **cek urutan ini di E2E**; hasil query dev menampilkan 21760 lebih dulu karena ORDER BY tanpa tie-break, perbaiki dengan tie-break di atas).
Nama donatur **jangan** masuk `audit_log`/log aplikasi.

---

#### 5. `GET .../queue[?include_submissions=1&include_batches=1&include_donation_confirm=1][&branch]` (report-api)
BFF menurunkan flag `include_*` dari `has_menu` (D8); klien **tidak** mengirim flag (diabaikan bila dikirim). Tidak ada param `month/year` (antrean = backlog saat ini). Sumber tanpa flag → `null`.
```json
{ "data": { "branch": null,
  "submissions": { "pending": 3, "processing": 1, "link_menu_key": "finance.monitoring.authorization" },
  "batches": { "pending": 0, "processing": 0, "failed": 0, "link_menu_key": "finance.upload.collection.approve" },
  "donation_confirm": { "unconfirmed": 0, "link_menu_key": "fundraising.donation.confirm" } } }
```
SQL (konstanta, terparameter):
```sql
-- submissions (cabang: otorisasi.submission.branch_code — verifikasi nama kolom di dev sebelum dipakai)
SELECT COUNT(*) FILTER (WHERE status = 'PENDING') AS pending,
       COUNT(*) FILTER (WHERE status = 'PROCESSING') AS processing
FROM otorisasi.submission
WHERE entity_type IN ('penghimpunan', 'upload_penghimpunan') AND status IN ('PENDING', 'PROCESSING')
  [AND branch_code = $1];

-- batch upload (type B = penghimpunan, M = multi-bank)
SELECT COUNT(*) FILTER (WHERE authstatus = 'P') AS pending,
       COUNT(*) FILTER (WHERE authstatus = 'Q') AS processing,
       COUNT(*) FILTER (WHERE authstatus = 'F') AS failed
FROM transaction.batchupload
WHERE batchuploadtype IN ('B', 'M') AND authstatus IN ('P', 'Q', 'F') [AND branchcode = $1];

-- konfirmasi donasi belum diproses (K7)
SELECT COUNT(DISTINCT t.transactionid) FROM transaction.transaction t
WHERE t.authstatus = 'F'
  AND EXISTS (SELECT 1 FROM transaction.transactionitem x
              JOIN transaction.accounttransactionitem a ON a.transactionitemid = x.transactionitemid
              WHERE x.transactionid = t.transactionid AND x.mutationtype = 'C' AND a.donorid IS NOT NULL)
  [AND t.branchcode = $1];
```
Tiga query independen (`asyncio.gather`); satu sumber gagal → sumber itu `null` + `error: true` (bukan menjatuhkan seluruh respons). `report-api` role DB harus punya `SELECT` pada `otorisasi.submission` dan `transaction.batchupload` — **verifikasi** (laporkan bila `permission denied`; jangan GRANT sendiri). Bila `report-api` tak berizin, alternatif: hitung antrean di api-python (diputuskan architect, bukan builder).
**Dev**: submissions 0/0 · batches 0/0/0 · donation_confirm 0 (kasus >0 diuji lewat pytest dengan fixture/monkeypatch, bukan data dev).

---

## DB / DWH
**Tanpa migrasi, tanpa DWH view baru.** View existing mencukupi: `dwh.v_collection` (realisasi, tren, komposisi, donatur unik/top), `dwh.v_fund_donor` (nama, tipe, `join_date`, `is_default_donor`), `dwh.v_fund_collection_target` (target tahunan). Tabel baca-langsung untuk antrean: `otorisasi.submission`, `transaction.batchupload`, `transaction.transaction` (+ item).
Kinerja: `v_collection` join 6 tabel (~250 rb baris). Wajib ukur `EXPLAIN (ANALYZE)` read-only di dev untuk `kpis` (scan ≤ 13 bulan) dan `trend` (12 bulan); target < 500 ms. Bila lebih lambat → **laporkan** ke architect (opsi: view ringkas / indeks `transaction.actualdate`) — jangan buat index/migrasi sendiri (butuh izin).

## Menu Key
Key: **`dashboard.collection`** (existing — D2). Label: "Dashboard Penghimpunan". Roles dev: ADM, PHP, QAC, SPVACC, SPVADM, SPVKEU, SPVPHP.
Key sumber (sudah ada, hanya dibaca untuk gating): `fundraising.report.top-donor`, `finance.monitoring.authorization`, `finance.upload.collection.approve`, `fundraising.donation.confirm`.
**Tidak ada perubahan** `menu-keys.ts` / `routes.ts` / `menu.ts` / seed (Layer seed = verifikasi saja).

## Frontend

- **Komponen** `apps_zakat/web-vue/src/shared/components/collection-dashboard/`: `CollectionDashboard.vue` (filter + grid), `CollectionKpiCards.vue`, `CollectionTrendChart.vue`, `CollectionFundDonut.vue`, `CollectionTopDonors.vue`, `CollectionQueueCards.vue`, `useCollectionDashboard.ts` (state filter + 5 `useFetch` independen), `types.ts`. **Reuse dulu**: `KpiCardWidget.vue`/`TrendChartWidget.vue` (`modules/finance/components/widgets/`) bila bisa diadaptasi; `PeriodFilter.vue`, `SearchSelect.vue`, `Card*`, `shared/utils/charts.ts`, `formatIdr` (`shared/utils/format.ts`). Chart.js via vue-chartjs; warna dari token `styles.css` (tidak membuat palet baru).
- **Halaman**: `/fundraising` — `DashboardView.vue` tetap memuat `<ModuleDashboard>` lalu `<CollectionDashboard v-if="auth.hasMenu(MENU_KEYS['dashboard.collection'])" />` (tanpa string hardcode). `/dashboard/collection` — `DashboardCollectionView.vue` dirombak: hapus seluruh data hardcoded, pasang `<CollectionDashboard />` (judul tetap "Dashboard Penghimpunan ZIS").
- **Filter**: `PeriodFilter` (bulan/tahun, default bulan berjalan) + `SearchSelect` cabang (opsi "Semua cabang" + `auth.branches`) **hanya tampil bila** `auth.user.branch_access==='all'`; single-branch: label cabang statis. Ubah filter → semua widget reload. Tombol Refresh (ikon `RefreshCw`).
- **Data**: `GET('/api/fundraising/dashboard/...')` via `shared/api/client.ts`; **auto-load saat mount** (dashboard — pengecualian eksplisit Aturan 7; bukan halaman laporan), tiap widget loading/error **independen**; gagal satu tidak mengganggu lainnya; tombol "Coba lagi" per widget; toast error (tanpa toast sukses — baca-saja, pengecualian Aturan 9).
- **KPI**: 4–5 kartu — Realisasi (+ chip ▲/▼ `delta_pct` vs bulan lalu, `null` → "—"); Capaian Target (progress, **disembunyikan bila `target.available=false`**, diganti catatan sesuai D6/dev: "Target belum diatur / berlaku global"); Transaksi (count, donatur unik, rata-rata); Donatur Baru.
- **Antrean**: kartu per sumber yang tidak `null`; angka > 0 bertone `warning`; klik → `router.push` ke route sumber (named route; ditampilkan hanya bila `auth.hasMenu(link_menu_key)`): otorisasi → `finance-monitoring-authorization`; batch → `finance-upload-collection-list` (route ZIS multi-bank: builder konfirmasi nama route dari `routes.ts`); konfirmasi donasi → `fundraising-donation-confirm` (konfirmasi nama route).
- **Top 10**: tabel (`rank`, nama, jenis Individu/Korporat, `formatIdr`, jumlah transaksi, badge trend: Baru/▲/▼/—). Widget disembunyikan bila endpoint 403 `MENU_DENIED` (D7).
- **Tren**: Chart.js `bar` (realisasi) + `line` (target; sembunyikan dataset bila semua `null`), label sumbu `MMM YY`, tooltip `formatIdr`; angka sumbu ringkas (Rb/Jt/M).
- **State**: skeleton loading, empty ("Belum ada penghimpunan pada periode ini"), error + retry. Responsif: grid `grid-cols-1 sm:grid-cols-2 lg:grid-cols-4`; tabel `overflow-x-auto`. Lucide icons, Tailwind saja, **tanpa inline `style`**, tanpa `console.log`/`alert`.
- Tanggal bila ada ditampilkan `dmy()`; payload ISO (tidak ada input tanggal bebas — hanya bulan/tahun).

## Keamanan
| Butir | Keputusan |
|---|---|
| Menu key per aksi | Semua endpoint aksi baca (`view`): `dashboard.collection`; `top-donors` + `fundraising.report.top-donor`; `queue` per-sumber lewat `has_menu` di BFF (D7/D8). Tanpa key → 403 `MENU_DENIED` + audit `menu_denied`; tanpa login → 401. |
| Scope cabang | **Semua** endpoint (KPI, tren, komposisi, top donor, antrean) difilter cabang: single → `primary_branch` dipaksa di BFF; param cabang lain → 403 `BRANCH_DENIED`; all → opsional. Report-api tidak pernah menerima cabang dari klien langsung. Target global **tidak bocor** ke single-branch (D6). Agregat dihitung setelah filter cabang. |
| Maker-checker / limit | Tidak berlaku (read-only; tidak menyentuh `otorisasi.*` selain `COUNT`). Tidak ada extractor nominal. |
| Identitas pelaku | Tidak ada tulis, tidak ada `userinput`. |
| PII | Hanya nama + jenis donatur di Top 10, dibatasi menu `fundraising.report.top-donor` (D7). Tidak ada no. identitas/telepon/alamat/email. Tidak ada export. Nama donatur tidak masuk audit/log. |
| Input | `month` 1–12, `year` 1900–2999, `branch` regex ≤20 alfanumerik, `limit` 1–10 (allowlist/validasi ketat); SQL terparameter, `CAST`, nama kolom konstanta. Param tak dikenal dibuang di BFF. |
| UI → api-python/report-api | Tidak langsung; hanya via BFF; FE hanya `VITE_API_BASE_URL`. |
| Error | 500 via `safe_error`; BFF memetakan timeout 504 / upstream 502 tanpa membocorkan detail. |
| Kinerja/DoS | Rentang dibatasi ≤ 13 bulan per query (tanpa param tanggal bebas), 5 endpoint ringan paralel, `limit` ≤ 10; timeout upstream BFF. |
| Pola bersama | Tidak mengubah pola BFF/report-api/SSO bersama → tidak ada kewajiban mirror wakaf (wakaf tidak punya modul ini). |
Reviewer wajib: `nuwis-security-reviewer` pada diff; HIGH diperbaiki sebelum selesai.

## Kriteria Penerimaan
1. 5 widget termuat independen; gagal satu tidak menjatuhkan lainnya; filter ulang tidak menampilkan data basi saat loading.
2. Angka dev (month=10, year=2026, semua cabang) cocok dengan tabel verifikasi tiap endpoint (toleransi 0,01 untuk nominal desimal); Σ komposisi = realisasi KPI.
3. `trend` selalu 12 titik berurutan, berakhir di periode terpilih; bulan kosong = 0.
4. Donatur default tidak muncul di Top 10 dan tidak dihitung di `unique_donors`/`new_donors`.
5. User single-branch: cabang lain pada query → 403 `BRANCH_DENIED`; `target.available=false`; selector cabang tersembunyi. User tanpa `dashboard.collection` → 403; tanpa `fundraising.report.top-donor` → `top-donors` 403 (widget tersembunyi); sumber antrean tanpa hak → `null`.
6. `/dashboard/collection` tidak lagi memuat data hardcoded; `/fundraising` menampilkan widget di bawah KPI lama tanpa mengubahnya.
7. `vue-tsc --noEmit` bersih; pytest report-api & BFF hijau; tidak ada inline style, `console.log`, raw `fetch`.
8. `nuwis-security-reviewer`: 0 HIGH.

---

## Addendum A — Ringkasan harian `dwh.agg_collection_daily` (2026-12-16, disetujui user: opsi a)

**Masalah**: di browser `kpis` ±15 s & `trend` ±8 s (paralel). Penyebab: scan `dwh.v_collection` YTD / 12 bulan ±2–2,5 s per query; bulan tunggal 0,4 s.

**Ukuran (dev)**: agregat seluruh histori (2024-01-01..2026-10-31) per (tanggal, cabang, dana) = **2.176 baris**, rebuild penuh **1,1 s**. Transaksi hari ini: index `idx_transaction_actualdate` → ms.

**Catatan**: tabel ETL `dwh.dim_*/dm_*/fact_*` + `etl_log/etl_watermark` ada tetapi KOSONG (ETL belum dibangun ulang) → tidak ada pipeline ETL yang bisa ditumpangi; refresh memakai pola loop background api-python (seperti sweeper otorisasi).

### Desain
1. **Migrasi** `infra/db/migrations/dwh/agg_collection_daily.sql` (idempotent, CAST bukan `::`):
   - `dwh.agg_collection_daily(actual_date DATE, branch_code VARCHAR, fund_entity <tipe sama dgn view>, amount NUMERIC(20,2), PRIMARY KEY (actual_date, branch_code, fund_entity))`.
   - `dwh.agg_collection_daily_meta(id SMALLINT PK CHECK (id=1), cutoff_date DATE NOT NULL, refreshed_at TIMESTAMPTZ NOT NULL, row_count INTEGER, duration_ms INTEGER)`.
   - Fungsi `dwh.refresh_agg_collection_daily() RETURNS INTEGER`: dalam satu transaksi → `DELETE` semua, `INSERT ... SELECT CAST(actualdate AS DATE), branch_code, fund_entity, SUM(amount) FROM dwh.v_collection WHERE authstatus='T' AND actualdate < CURRENT_DATE GROUP BY 1,2,3`, upsert meta `cutoff_date = CURRENT_DATE`. Pembaca melihat snapshot lama/baru secara konsisten (MVCC). Filter `'T'` = D3 (bila keputusan K4 berubah, ubah fungsi ini + query live).
   - Panggil fungsi sekali di akhir migrasi (initial load).
2. **Job refresh** di api-python zakat: modul `app/modules/dwh_refresh/` (atau lokasi sesuai konvensi) — `refresh_collection_daily()` memanggil `SELECT dwh.refresh_agg_collection_daily()` di bawah `pg_try_advisory_lock` (lewati bila terkunci); `run_..._forever(interval)` default **600 s** (env `COLLECTION_DAILY_REFRESH_SECONDS`, 0 = nonaktif); didaftarkan di `main.py` lifespan seperti sweeper (startup + loop, cancel saat shutdown). Log: jumlah baris + durasi saja. Gagal → log exception, loop lanjut.
3. **report-api** `fundraising/dashboard/service.py` — query **hybrid** untuk semua penjumlahan amount:
   - `amount(range, branch, group_by)` = SUM dari `agg_collection_daily` untuk `actual_date < cutoff` ∪ SUM `v_collection` (`authstatus='T'`) untuk `actualdate >= cutoff` (dibatasi ke range). `cutoff` dibaca dari meta; **bila meta kosong/tabel tidak ada → fallback penuh ke v_collection** (perilaku lama).
   - Pakai untuk: `kpis` (realized, prev_realized, ytd_realized), `trend` (12 bulan), `composition`.
   - `kpis.trx_count` & `unique_donors` tetap query live v_collection **bulan terpilih saja** (bukan lagi satu query YTD besar).
   - `top-donors` & `queue` tidak berubah.
   - Respons `kpis`/`trend`/`composition` tambah field opsional `data_as_of` (ISO timestamp `refreshed_at`) — non-breaking.
4. **Kriteria**: angka dev Okt-2026 identik dengan §Angka Verifikasi (realized, prev, YTD, trend 12 titik, composition); `kpis` < 1 s & `trend` < 1 s di report-api; E2E `testing/api-e2e/e2e-dashboard-penghimpunan.sh` tetap 64/64.

---

## Addendum B — Widget "Status Upload HC" (2026-12-17) — DIKONFIRMASI USER (di dashboard penghimpunan; nominal+uploader hanya all-branch; bug upload HC = issue terpisah)

**Kebutuhan user**: dashboard yang menunjukkan HC (payroll karyawan, ZIS rutin) sudah diupload atau belum — HC = 1 batch per bulan.

**Data (dev, read-only)**: `transaction.humancapitalbatch` 165 batch (2013-01 … 2026-10), tidak ada periode ganda. Kolom yang ADA: `batchid, description, batchperioddesc ('PERIODE <BULAN> <YYYY>', 100% cocok pola), uploaddate, uploaduserid, transactiondate, namafile`. Item: `humancapitalbatchitem` (±7.200 karyawan/batch; amountzakat/infaq/anakasuh/anakyatim/wakaf/qurban; `iscreateemployeedata='T'` = donatur baru). Upload biasanya tgl 23–25. **Dev: Juli 2026 TIDAK ADA batch** (kasus nyata gap).

**Temuan pra-ada (bukan scope)**: `infra/db/migrations/transaction/012_create_humancapital_tables.sql` = `CREATE TABLE IF NOT EXISTS` atas tabel legacy yang sudah ada → kolom `branchcode/grandtotal/totalrecord/total*/submissionid/created_at/updated_at` tidak pernah dibuat dan `batchid` tanpa default; `finance/upload/hc_zis/commit.py:329` meng-INSERT kolom tersebut tanpa `batchid` → upload HC dari aplikasi baru akan gagal. Dashboard ini hanya memakai kolom yang ada.

### Desain
- **Periode** = parse `batchperioddesc` (`PERIODE <NAMA_BULAN_ID> <YYYY>`); fallback bulan `transactiondate` bila tidak cocok pola.
- **Endpoint** `GET /api/fundraising/dashboard/hc-status?year=YYYY` (report-api → BFF, gate `dashboard.collection`, pola sama dengan endpoint dashboard lain). Respons:
  - `months[12]`: `{ period: 'YYYY-MM', status: 'uploaded'|'missing'|'due'|'upcoming', batch_id, uploaded_at, uploaded_by, transaction_date, employee_count, new_employee_count, total_amount, prev_delta: { employee_count, total_amount } }`
    - `uploaded` = ada batch; `missing` = bulan lampau tanpa batch; `due` = bulan berjalan belum ada batch; `upcoming` = bulan depan.
  - `summary`: `{ last_period, last_uploaded_at, uploaded_count, missing_periods[], current_status }`
  - ~~Amount (`total_amount`, `prev_delta.total_amount`) & `uploaded_by` hanya untuk `branch_access='all'`; single-branch → `null` (HC = total lembaga, mengikuti preseden D6)~~
  - **Revisi 2026-12-17 (keputusan user):** nominal (dan `uploaded_by`) dikirim ke **semua** pemegang menu `dashboard.collection` / `dashboard.finance` / `dashboard.overview`, termasuk single-branch. BFF selalu meneruskan `include_amounts=1`. Widget juga tampil di Dashboard Keuangan dan Overview; kartu bulan menampilkan tanggal transaksi, karyawan + delta, donatur baru, dan nominal penuh (tanpa panel detail).
- **UI** (`shared/components/collection-dashboard/CollectionHcStatus.vue`, dipasang di `CollectionDashboard`):
  - Banner status bulan berjalan: "HC Desember 2026 belum diupload" (warning) / "sudah diupload tgl …" (success) + daftar bulan terlewat (danger).
  - Grid 12 bulan (filter tahun ikut filter dashboard): ✓ hijau (tgl upload, jumlah karyawan), ✗ merah (terlewat), ⏳ kuning (bulan berjalan), abu-abu (akan datang). Klik bulan uploaded → detail ringkas (karyawan, baru, total, Δ vs bulan sebelumnya).
  - Tombol "Upload HC" → `finance-upload-zis-routine` (bila `hasMenu('finance.upload.zis_routine')`), "Daftar Upload" → `finance-upload-zis-routine-list` (bila punya menu).
- **Tes**: pytest report-api (parse periode + fallback, status 4 kasus termasuk Januari/Desember, delta lintas tahun, amount null untuk branch), pytest BFF (gate + single-branch amount null), E2E tambah kasus `hc-status` (dev 2026: Juli `missing`, Okt `uploaded` 7.229 karyawan, Nov `missing`, Des `due`).
