# Specs: Dashboard Program — Kanban Posisi Penyaluran
**Portal**: zakat (wakaf tidak punya domain distribution — tidak ada mirror)
**Domain**: `distribution` (tanpa menu key baru; memakai `distribution.program.memo-regular` / `distribution.program.memo-non-regular`)
**Tipe**: Report-like dashboard widget (read-only, tanpa tulis DB)
**Legacy Ref**: — (fitur baru, bukan migrasi)
**Tanggal**: 2026-12-14

## Tujuan

Di Dashboard Program (`/distribution`, `apps_zakat/web-vue/src/modules/distribution/views/DashboardView.vue`), di bawah KPI
`ModuleDashboard`, tampilkan papan kanban **posisi penyaluran per memo**: tiap kartu = 1 memo realisasi
(`program.realizationmemo`, PK `realmemoid`), tiap kolom = tahap penyaluran. Posisi dihitung **server** (tidak ada drag-drop).

Relasi data: `program.realization.realmemoid` → memo (1 memo : n realisasi); `program.realizationreturn.realizationid` → realisasi.
Catatan data: `realization.transactionid` selalu NULL (tidak ada tahap posting) → tahap "posted" sengaja tidak ada.
`realizationmemotype`: `'R'` = Rutin, `'N'` = Non Rutin.

## Aturan Klasifikasi Kolom (prioritas berurutan, tiap memo tepat satu kolom)

| # | `stage` | Label UI | Kondisi |
|---|---|---|---|
| 1 | `memo` | Memo | tidak ada baris `realization` untuk memo ini |
| 2 | `partial` | Realisasi Sebagian | `SUM(r.realizationamount) < rm.realmemoamount` |
| 3 | `awaiting_lpj` | Menunggu LPJ | ada realisasi `statusreceivables='Y'` **dan** `COALESCE(statusreclpj,'T') <> 'Y'` |
| 4 | `done` | Selesai | selain di atas |

Aturan 2 dievaluasi sebelum 3 (memo yang belum terealisasi penuh tetap di "Realisasi Sebagian" meski ada LPJ tertunda).
Fungsi klasifikasi murni di `service.py` (`classify_stage(realization_count, realized_amount, memo_amount, has_pending_lpj)`)
agar bisa di-pytest; SQL menghitung agregat yang sama dan CASE-nya **harus identik** dengan fungsi ini (ada test paritas pada data fixture).

## Alur Data

```mermaid
sequenceDiagram
  actor U as User
  participant V as Vue (MemoPipelineKanban)
  participant B as BFF (bff-api :7000)
  participant P as api-python (:8000)
  participant D as mziss_laz (program.*)
  U->>V: buka /distribution (mount) / ubah filter / klik Refresh
  V->>B: GET /api/distribution/dashboard/memo-pipeline?date_from&date_to[&memo_type][&branch_code]
  B->>B: require_any_menu(memo-regular, memo-non-regular, view) + resolve cabang (single → primary_branch dipaksa)
  B->>P: GET /api/distribution/dashboard/memo-pipeline (+ branch_code / scope_branch, ...)
  P->>D: 1 query CTE agregat (parameterized)
  D-->>P: baris per memo + stage
  P-->>B: { data: { stages: [4 kolom] } }
  B-->>V: JSON apa adanya
  V-->>U: 4 kolom (count, total, ≤50 kartu)
```

## Endpoint API

### api-python — `GET /api/distribution/dashboard/memo-pipeline`
Modul baru `apps_zakat/api-python/app/modules/distribution/dashboard/{__init__,router,service,schema}.py`
(router prefix `/distribution/dashboard`, daftar di `app/main.py` dekat baris 61–62 `include_router(..., prefix="/api")`).

Query:
| Param | Tipe | Aturan |
|---|---|---|
| `date_from` | `YYYY-MM-DD` | **wajib**; di-parse `date.fromisoformat` → 422 `VALIDATION_ERROR` bila salah |
| `date_to` | `YYYY-MM-DD` | **wajib**; `date_to < date_from` → 422; rentang maks 366 hari → 422 (cegah scan besar) |
| `memo_type` | `R`/`N` | opsional; selain itu 422 (allowlist) |
| `branch_code` | str ≤10 | opsional filter cabang |
| `scope_branch` | `ScopeBranch` | diisi BFF untuk single-branch; bila terisi **menimpa** `branch_code` |

Respons (`ok({...})` → `{data, meta}`), JSON English snake_case:
```json
{ "data": { "date_from": "2026-01-01", "date_to": "2026-12-14", "item_limit": 50,
  "stages": [
    { "stage": "memo",         "label": "Memo",               "count": 245, "total_amount": 47981036150, "items": [ <card>, ... ≤50 ] },
    { "stage": "partial",      "label": "Realisasi Sebagian", "count": 66,  "total_amount": 22406659892, "items": [] },
    { "stage": "awaiting_lpj", "label": "Menunggu LPJ",       "count": 0,   "total_amount": 0,           "items": [] },
    { "stage": "done",         "label": "Selesai",            "count": 197, "total_amount": 8044252248.8, "items": [] } ] } }
```
Selalu mengembalikan **4 kolom** dalam urutan tetap (kolom kosong = count 0, items `[]`).

Kartu (`<card>`): `memo_id`, `memo_number`, `memo_subject`, `memo_date` (ISO `YYYY-MM-DD`), `memo_type` (`R`/`N`), `branch_code`,
`memo_amount`, `realized_amount`, `realization_count`, `age_days` (= `CURRENT_DATE − memo_date`, integer ≥ 0), `has_return` (bool).
Alias kolom legacy di SELECT (`rm.realmemoid AS memo_id`, `rm.realmemonumber AS memo_number`, `rm.realmemosubject AS memo_subject`,
`CAST(rm.realmemodate AS DATE) AS memo_date`, `rm.realizationmemotype AS memo_type`, `rm.branchcode AS branch_code`,
`rm.realmemoamount AS memo_amount`). Nominal dikirim sebagai angka (float) — pola `float(r[...])` seperti `realization_memo/service.py:36`.

`total_amount` kolom = `SUM(memo_amount)` **semua** memo di kolom (agregat penuh server, bukan hanya 50 yang tampil).
`items` = maks **50** terbaru per kolom: `ORDER BY memo_date DESC, memo_id DESC` (`ROW_NUMBER() OVER (PARTITION BY stage ...) <= 50`).

### Rancangan query (satu CTE, parameterized, `CAST(x AS type)` — bukan `::`)
```sql
WITH base AS (
  SELECT rm.realmemoid, rm.realmemonumber, rm.realmemosubject,
         CAST(rm.realmemodate AS DATE) AS memo_date,
         rm.realizationmemotype, rm.branchcode, rm.realmemoamount
  FROM program.realizationmemo rm
  WHERE CAST(rm.realmemodate AS DATE) >= $1 AND CAST(rm.realmemodate AS DATE) <= $2
    [AND rm.realizationmemotype = $n] [AND rm.branchcode = $n]
), agg AS (
  SELECT b.realmemoid,
         COUNT(r.realizationid)                                  AS realization_count,
         COALESCE(SUM(r.realizationamount), 0)                   AS realized_amount,
         COALESCE(BOOL_OR(r.statusreceivables = 'Y'
                  AND COALESCE(r.statusreclpj, 'T') <> 'Y'), FALSE) AS has_pending_lpj,
         COALESCE(BOOL_OR(EXISTS (SELECT 1 FROM program.realizationreturn rr
                                  WHERE rr.realizationid = r.realizationid)), FALSE) AS has_return
  FROM base b LEFT JOIN program.realization r ON r.realmemoid = b.realmemoid
  GROUP BY b.realmemoid
), staged AS (
  SELECT b.*, a.*, CASE WHEN a.realization_count = 0 THEN 'memo'
                        WHEN a.realized_amount < b.realmemoamount THEN 'partial'
                        WHEN a.has_pending_lpj THEN 'awaiting_lpj'
                        ELSE 'done' END AS stage
  FROM base b JOIN agg a USING (realmemoid)
), ranked AS (
  SELECT staged.*,
         ROW_NUMBER() OVER (PARTITION BY stage ORDER BY memo_date DESC, realmemoid DESC) AS rn,
         CAST(COUNT(*) OVER (PARTITION BY stage) AS INTEGER) AS stage_count,   -- dihitung SEBELUM filter rn
         SUM(realmemoamount) OVER (PARTITION BY stage)          AS stage_total
  FROM staged)
SELECT stage, ..., stage_count, stage_total
FROM ranked WHERE rn <= 50 ORDER BY stage, rn
```
Builder boleh memecah jadi dua query (agregat per stage + 50 kartu) bila rencana eksekusi lebih baik, **asalkan tetap 1 round-trip per
endpoint call logis dan CASE identik**. Kolom stage kosong tidak muncul di hasil → service mengisi default 0.
> ⚠️ `stage_count`/`stage_total` WAJIB dihitung di CTE `ranked` (sebelum `WHERE rn <= 50`); window di SELECT luar akan terpotong di 50. Test: kolom `memo` dev 2026 harus count 245, bukan 50.

Verifikasi kinerja: `EXPLAIN (ANALYZE)` di dev (read-only); `realization.realmemoid` **tidak** ber-index (dicek 2026-12-14; tabel ~9,7rb baris, seq scan wajar) — bila seq scan > 200 ms,
**laporkan** ke architect (jangan buat index sendiri; migrasi DB butuh izin).

Pola yang ditiru:
- Router: `modules/distribution/realization/router.py:1-60` — `ping()` → 503 `DB_UNAVAILABLE`, `ok()`/`err()` dari `app.shared.response`, `ScopeBranch` (`app/shared/scope.py:22`), `Query(max_length=...)`.
- Service query bergaya: `realization_memo/service.py:98-170` (`fetch_all`, `fetch_one` dari `app.shared.db`, `CAST(rm.realmemodate AS DATE)`).
- Scope: `distribution/scope_guard.py` + `shared/scope.py:34 add_branch_filter` — endpoint **list/agregat** (bukan by-id) sehingga tidak memakai `in_scope`; sebagai gantinya `effective_branch = scope_branch or branch_code` lalu filter `rm.branchcode = $n` (kolom konstanta kode).
- Error: `app.shared.errors.safe_error` untuk 500 (jangan bocorkan SQL/exception).

### BFF — `GET /api/distribution/dashboard/memo-pipeline`
File baru `apps_zakat/bff-api/app/modules/distribution/dashboard.py`; `router = APIRouter(prefix='/api/distribution/dashboard', tags=['distribution-dashboard'])`;
daftarkan di `apps_zakat/bff-api/app/main.py` (impor dekat baris 64–65, `include_router` dekat baris 260–261).

- **Gate any-of**: `Depends(require_any_menu('distribution.program.memo-regular', 'distribution.program.memo-non-regular', action='view'))`
  — **sudah tersedia** di `bff-api/app/services/auth.py:409` (dipakai `generalaffair/assets.py:171`). Tidak perlu helper baru. Tolak → 403 `MENU_DENIED` + audit `menu_denied`.
  Catatan: gate any-of tidak membatasi `memo_type` per hak menu. User yang hanya punya `memo-regular` tetap bisa meminta `memo_type=N`.
  **Keputusan**: BFF memaksa `memo_type` mengikuti hak menu — bila user hanya punya salah satu key, BFF menimpa `memo_type` ke tipe yang boleh
  (R untuk memo-regular, N untuk memo-non-regular) memakai `has_menu(request, key, 'view')` (`services/auth.py:129`); user punya keduanya → param bebas.
- **Cabang**: pola `_resolve_branch` (`realization_memo.py:17-21`): `branch_access='single'` → `branch_code` = `primary_branch` **dipaksa** (param klien diabaikan);
  `all` → teruskan `branch_code` dari query bila ada. Selain itu kirim `**branch_scope(request)` (`services/session_ctx.py:138`) sebagai `scope_branch` (defense in depth; `branch_scope` melempar 403 `BRANCH_DENIED` bila single tanpa primary).
- Param klien: `date_from`, `date_to` (wajib → bila kosong BFF mengembalikan 422 `VALIDATION_ERROR` tanpa memanggil api-python), `memo_type`, `branch_code`.
- Proxy: `get_api_python('/api/distribution/dashboard/memo-pipeline', params=...)` (`services/proxy.py:44`), relay status + JSON (`JSONResponse(status_code=downstream.status_code, content=downstream.json())`) seperti `realization_memo.py:57`.
- Tidak ada tulis, tidak ada `save-and-submit`, tidak ada audit tulis.

### Frontend
- **Komponen**: `apps_zakat/web-vue/src/modules/distribution/components/dashboard/MemoPipelineKanban.vue` (+ `useMemoPipeline.ts`, `types.ts` di folder yang sama; pola folder seperti `components/realization-memo/`).
- **Dipasang** di `DashboardView.vue` di bawah `<ModuleDashboard …/>`; `v-if="auth.hasMenu('distribution.program.memo-regular') || auth.hasMenu('distribution.program.memo-non-regular')"` (`auth.store.ts:55 hasMenu`; keys diambil dari konstanta `MENU_KEYS`, tanpa string hardcode — daftar `shared/constants/menu-keys.ts:91-92`).
- **Data**: `GET('/api/distribution/dashboard/memo-pipeline', { date_from, date_to, memo_type? })` via `shared/api/client.ts`; state lewat `useFetch` (`shared/composables/useFetch.ts`) → loading/error/data **independen** (gagal di widget ini tidak mengganggu KPI). Tidak mengirim `branch_code` (cabang diatur BFF).
- **Auto-load saat mount** (dashboard, bukan halaman laporan — pengecualian eksplisit dari Aturan 7 CLAUDE.md), reload saat filter berubah / klik Refresh.
- **Filter**: `DateField.vue` ×2 (default `date_from` = 1 Jan tahun berjalan, `date_to` = hari ini, keduanya ISO), pilihan jenis (Semua / Rutin / Non Rutin — komponen select dari `shared/components/`), tombol Refresh (ikon `RefreshCw`, disabled saat loading). Validasi FE: `date_from > date_to` → toast error, tidak memanggil API.
- **Header kolom**: label + badge `count` + total rupiah (`formatIdr` dari `shared/utils/format.ts:1`).
- **Kartu**: nomor memo + subjek (truncate), `dmy(memo_date)` (`shared/utils/date.ts:2`), badge jenis (Rutin/Non Rutin), progress bar `realized_amount / memo_amount` (lebar via class Tailwind bertingkat / CSS var **bukan** atribut `style` inline — bila perlu lebar dinamis gunakan komponen `shared/components` yang sudah ada atau `w-[…%]` dari tabel bucket 0–100 step 5), nominal `formatIdr`, badge amber "> 90 hari" bila `age_days > 90` **hanya di kolom `memo` & `partial`**, badge "Ada pengembalian" bila `has_return`.
- **Klik kartu**: `router.push({ name: 'distribution-program-memo-regular' | 'distribution-program-memo-non-regular' })` sesuai `memo_type` (named route, `routes.ts:85-94`); bila user tak punya menu tipe tsb → kartu non-interaktif (tanpa tautan).
- **Info batas**: bila `count > items.length` → "Menampilkan 50 dari N".
- **State**: loading (skeleton kolom), error (alert + tombol "Coba lagi"), kolom kosong ("Tidak ada memo"), toast gagal. Sukses tidak perlu toast (read-only refresh) — **pengecualian** Aturan 9 karena bukan aksi mutasi; error toast wajib.
- **Responsif**: `grid grid-cols-4` di `lg` ke atas; di bawahnya `flex overflow-x-auto` dengan kolom `min-w-[260px]`. Ikon Lucide, Tailwind saja, tanpa inline style, tanpa `console.log`.
- Tidak mengubah `routes.ts` (halaman sudah ada) dan `menu.ts`.

## DB / DWH
Tabel (read-only): `program.realizationmemo` (`realmemoid`, `realmemonumber`, `realmemosubject`, `realmemodate`, `realmemoamount`, `realizationmemotype`, `branchcode`),
`program.realization` (`realizationid`, `realmemoid`, `realizationamount`, `statusreceivables`, `statusreclpj`),
`program.realizationreturn` (`realizationid`). Tanpa migrasi, tanpa DWH view (Layer 1 = tidak ada).

## Menu Key
Tidak ada key baru. Memakai `distribution.program.memo-regular` & `distribution.program.memo-non-regular` (sudah di `shared/constants/menu-keys.ts:91-92`, route `routes.ts:85-94`).
Seed: **no-op** — langkah seed-gen hanya memverifikasi 3-way konsistensi (menu-keys.ts ↔ routes.ts ↔ seed existing) dan bahwa role pemilik (mis. `DIST`/`SPVDIST`) sudah punya aksi `view` di kedua key.
Roles: mengikuti role_menu existing kedua key (tidak diubah).

## Keamanan
| Butir | Keputusan |
|---|---|
| Menu key per aksi | satu aksi baca (`view`) — any-of `memo-regular`/`memo-non-regular`; `memo_type` dibatasi sesuai hak menu (lihat BFF) |
| Scope cabang | endpoint agregat/list: single → `primary_branch` dipaksa di BFF **dan** `scope_branch` di api-python (menimpa `branch_code`); all → `branch_code` opsional. Total & count dihitung setelah filter cabang → tidak membocorkan angka cabang lain |
| Maker-checker / limit | tidak berlaku (read-only; tidak menyentuh `otorisasi.*`) |
| Identitas pelaku | tidak ada tulis; tidak ada `userinput` |
| PII | kartu hanya memuat nomor/subjek memo, tanggal, nominal, cabang — **tanpa** nama mustahiq/penerima; tidak ada export |
| Input | `date_*` di-parse ISO, rentang ≤ 366 hari, `memo_type` allowlist `R/N`, `branch_code` ≤10 & parameterized; kolom/tabel SQL konstanta kode |
| UI → api-python | tidak langsung; hanya via BFF; FE hanya `VITE_API_BASE_URL` |
| Error | 500 lewat `safe_error`; FE menampilkan pesan generik |
| Kinerja/DoS | satu query agregat, `LIMIT` 50/kolom, rentang dibatasi; timeout BFF `get_api_python` 10 s |
Reviewer wajib: `nuwis-security-reviewer` pada diff; HIGH diperbaiki sebelum selesai. Tidak menyentuh pola bersama (BFF auth/report-api/SSO) → tidak ada kewajiban mirror wakaf.

## Angka Verifikasi (dev `mziss_laz_dev`, memo 2026-01-01 … 2026-12-14, semua cabang, tanpa filter jenis)
| Stage | Count | Total memo |
|---|---|---|
| memo | 245 | Rp 47.981.036.150 |
| partial | 66 | Rp 22.406.659.892 |
| awaiting_lpj | 0 | Rp 0 |
| done | 197 | Rp 8.044.252.248,8 |

(Total 508 memo.) Hasil endpoint pada filter yang sama harus identik; jumlah kolom = total memo dalam rentang (tiap memo tepat 1 kolom).
Untuk `awaiting_lpj` (0 di dev) paritas SQL-vs-fungsi dibuktikan lewat pytest fixture, bukan data dev.

## Kriteria Penerimaan
1. 4 kolom selalu hadir; Σ count = jumlah memo dalam filter; setiap memo tepat 1 kolom.
2. Angka dev di atas cocok (E2E, toleransi 0,01 untuk total desimal).
3. `items` ≤ 50 per kolom, urut `memo_date DESC, memo_id DESC`; `count`/`total_amount` = agregat penuh.
4. User single-branch hanya melihat cabangnya (E2E: `branch_code` lain pada query diabaikan/ditolak); user tanpa kedua menu → 403 `MENU_DENIED`; tanpa login → 401.
5. Widget gagal tidak menjatuhkan KPI; filter ulang tidak menampilkan data basi saat loading.
6. `vue-tsc --noEmit` bersih; tidak ada inline style, `console.log`, atau raw `fetch`.

---

## Addendum 2026-12-14 — Detail kartu (klik kartu → info detail memo)

Permintaan user: klik kartu kanban menampilkan info detail sesuai nomor memo (menggantikan navigasi langsung ke list memo).

**api-python** `GET /api/distribution/dashboard/memo-pipeline/{memo_id}` (`dashboard/router.py`, `service.get_memo_pipeline_detail`)
- Query `memo_type` (R|N, opsional — diisi BFF sesuai hak menu; beda jenis → 404), `scope_branch` (ScopeBranch).
- `in_scope(REALIZATION_MEMO, memo_id, scope_branch)` sebelum query → memo cabang lain = 404 `NOT_FOUND`.
- Respons: `memo_id, memo_number, memo_subject, memo_date, memo_type, memo_from, memo_to, branch_code, user_input, memo_amount,
  realized_amount, return_amount, age_days, stage, stage_label, details[] {memo_detail_id, mustahiq_name, product_name,
  program_detail_name, amount}, realizations[] {realization_id, realization_date, realization_description, realization_location,
  realization_amount, status_receivables, status_reclpj, return_amount, return_count}`.
- `stage` dihitung dengan `classify_stage` atas nilai **Decimal** mentah → identik dengan CASE SQL kanban (test 0.1+0.2=0.3).

**BFF** `GET /api/distribution/dashboard/memo-pipeline/{memo_id}` — gate `require_any_menu` sama; `memo_type` dipaksa via
`_allowed_memo_type` (user hanya satu menu memo); single-branch → `**branch_scope(request)`; parameter klien diabaikan.

**FE** `components/dashboard/MemoPipelineDetailModal.vue` (shared `Modal.vue`, size xl). Semua kartu dapat diklik → modal:
header (nomor, badge tahap & jenis, perihal), info (tanggal `dmy`, umur, cabang, inputer, dari, kepada), ringkasan
(nominal, terealisasi %, sisa, pengembalian), tabel Realisasi (tanggal, keterangan, lokasi, nominal, uang muka, LPJ Sudah/Belum,
pengembalian), tabel Rincian Mustahiq (+ total). Footer: "Buka halaman memo" (hanya bila punya menu jenis memo tsb) + Tutup.
Loading skeleton, error alert + "Coba lagi" + toast error.

**Keamanan**: nama mustahiq kini tampil di dashboard — hanya untuk pemegang menu memo yang sama, yang memang sudah melihat
data ini di halaman memo. Tidak ada export.
