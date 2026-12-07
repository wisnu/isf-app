# TSD HR / Kepegawaian — Penggajian (Parameter & Slip Gaji · maker-checker · tanpa GL)

| Item | Nilai |
|---|---|
| Dokumen | TSD (Technical Specification Document) · modul HR / Kepegawaian (`hr`) · review DB & alur proses |
| Fungsi | Master parameter penggajian (grup, komponen, rencana gaji + item, variabel formula), kalkulasi pratinjau slip, **pengajuan slip gaji** (diotorisasi SPVGA), daftar/detail/ekspor slip, rekap penggajian (baca) |
| Portal Zakat | `apps_zakat/*`, DB bisnis `mziss_laz` (dev `mziss_laz_dev`), schema `personalia` + `otorisasi` |
| Versi / tanggal | 1.0 / 2026-12-07 |
| Menu key | `hr.payroll.parameter-groups` · `hr.payroll.parameters` · `hr.payroll.schemes` · `hr.payroll.variables` · `hr.payroll.slips` · `hr.report.payroll-recap` (baca); approver: `hr.approval.payroll_param`, `hr.approval.salary_slip` |
| entity_type | `hr_payroll_param` (grup/komponen/rencana/variabel; aksi create/edit/delete/set_status) · `hr_salary_slip` (aksi create saja) |
| Kode transaksi | – (tidak ada `ENTITY_TRANSACTION_CODE` → tanpa cek limit → **selalu PENDING**) |
| Jurnal / GL | **Tidak ada** (slip hanya mencatat riwayat gaji di `personalia`) |
| File acuan FE | `web-vue/src/modules/hr/views/payroll/{ParamGroupView,ParamItemView,SchemeListView,SchemeFormView,VariableView,SlipListView,SlipFormView,SlipDetailView}.vue`, `views/reports/PayrollRecapReportView.vue`, `composables/{usePayrollSubmit,usePagedList}.ts`, `routes.ts:151-212` |
| File acuan BFF | `bff-api/app/modules/hr/payroll.py`; registrasi `finance/monitoring.py` (`_ENTITY_MENU` :39-40, `_ENTITY_APPROVER_MENU` :73-74, `_PAYROLL_PARAM_KIND_MENU`) |
| File acuan api-python | `api-python/app/modules/hr/payroll/{router,schema,service,repo,formula,authorization}.py`; registrasi `monitoring/authorization/service.py` (dispatcher :91-92, `_HOLD_GUARD_PROVIDERS` :120-121) |
| DDL / seed | `infra/db/migrations/personalia/006_hr_payroll_guards.sql`; `seed/seed-entity-config-hr-payroll.sql`; `seed/seed-menu-hr-payroll.sql` |

> Semua path `file:baris` relatif ke `apps_zakat/`. Dokumen **tidak untuk dieksekusi**. Mekanisme maker-checker generik dijelaskan di [../finance/00-authorization.md](../finance/00-authorization.md) (save-and-submit [#cell-b3](../finance/00-authorization.md#cell-b3), approve [#cell-b5](../finance/00-authorization.md#cell-b5), dispatch [#cell-b6](../finance/00-authorization.md#cell-b6), registry [#cell-b10](../finance/00-authorization.md#cell-b10)); dokumen ini hanya merinci bagian khas penggajian. Dasar domain: [ADR-0003](../../../adr/0003-otorisasi-hr-ga-dan-domain-hr.md).
> Kehadiran (`attendance`) menjadi sumber variabel formula: [04-attendance.md](04-attendance.md).

Ringkasan:

1. **Semua tulisan** (parameter maupun slip) hanya lewat `POST /api/finance/monitoring/authorization/save-and-submit/` (di-proxy BFF HR). Tidak ada jalur tulis langsung ke tabel `personalia.salary*`. Status akhir `PENDING` → supervisor GA (`SPVGA`) menyetujui → dispatcher menulis tabel target dalam **satu transaksi**.
2. **Hold guard** (`param_submit_guard` / `slip_submit_guard`) berjalan sebelum submission dipersist: kanonikalisasi payload, validasi DB, `pg_advisory_xact_lock(hashtext(...))`, tolak bila sudah ada submission `PENDING/PROCESSING` untuk objek yang sama (409 `PENDING_SUBMISSION`). Payload yang tersimpan = payload **kanonik server** (slip: item & total dihitung server).
3. **Slip gaji**: pratinjau `calculate-preview` menghitung item skema aktif memakai **formula engine AST aman** (`formula.py`) dan variabel (parameter global + agregat kehadiran + data karyawan). Slip yang tercatat **terkunci** (hanya `create`).
4. Dispatcher slip: `INSERT salaryhistory` + `INSERT salaryitemhistory` (hanya item aktif) + `UPDATE employee.salaryhistoryid` bila periode terbaru. Dispatcher **tidak menjalankan ulang formula**: ia memvalidasi keanggotaan item pada skema dan konsistensi total terhadap payload yang sudah dilihat approver.
5. Dispatcher gagal → status kembali `PENDING` + `dispatch_error` (mekanisme [00-authorization B6](../finance/00-authorization.md#cell-b6)); tanpa GL.

## Peta alur

```mermaid
flowchart TD
    subgraph FE["Front End · web-vue"]
        A1["A1 Route /hr/payroll/{parameter-groups,parameters,schemes,variables,slips}"]
        A2["A2 Layar & form"]
        A3["A3 Lookup · calculate-preview"]
        A4["A4 Ajukan (usePayrollSubmit / save slip)"]
    end
    subgraph BFF["BFF · bff-api (hr/payroll.py)"]
        B1["B1 require_menu · payroll_tier · model Pydantic · _submit → save-and-submit"]
    end
    subgraph API["api-python"]
        B2["B2 canonicalize_param / parse_slip_input"]
        B3["B3 hold guard + validasi DB + advisory lock"]
        B4["B4 otorisasi.submission PENDING (00-authorization)"]
        D["B5 dispatcher dalam 1 transaksi"]
    end
    subgraph DB["PostgreSQL · mziss_laz"]
        S[("otorisasi.submission · approval_log")]
        T[("salaryitemparametergroup · salaryitemparameter · salaryscheme · salaryitemscheme · parameterglobal")]
        H[("salaryhistory · salaryitemhistory · employee")]
    end
    subgraph F1["① PENGAJUAN — belum menulis tabel target"]
        A2 --> A3 --> A4 --> B1 --> B2 --> B3 --> B4 --> S
    end
    subgraph F2["② OTORISASI SPVGA → DISPATCH"]
        S -. "approve (hr.approval.*)" .-> D
        D --> T
        D --> H
    end
```

Daftar cell:

| Cell | Nama | Tahap | Dari | Lanjut ke |
|---|---|---|---|---|
| [A1](#cell-a1) | Route & akses | FE | – | A2 |
| [A2](#cell-a2) | Layar & field | FE | A1 | A3, A4 |
| [A3](#cell-a3) | Lookup & kalkulasi pratinjau | FE | A2 | A4 |
| [A4](#cell-a4) | Ajukan (payload) | FE → SIMPAN | A2, A3 | [B1](#cell-b1) |
| [A5](#cell-a5) | Daftar, detail, ekspor, rekap | FE | A1 | B1 (GET) |
| [B1](#cell-b1) | BFF route | SIMPAN | A4 | B2 |
| [B2](#cell-b2) | Model input & kanonikalisasi | SIMPAN | B1 | B3 |
| [B3](#cell-b3) | Validasi & hold guard | SIMPAN | B2 | B4 |
| [B4](#cell-b4) | Submission (persiapan otorisasi) | SIMPAN | B3 | B5 |
| [B5](#cell-b5) | Posting dispatcher (B5.1–B5.9) | SIMPAN | B4 | B6 |
| [B6](#cell-b6) | Kalkulasi slip & formula engine | Referensi | A3, B3 | – |
| [B7](#cell-b7) | Hasil & error | HASIL | B5 | – |

---

## Bagian A · Front End

<a id="cell-a1"></a>
### Cell A1 · Route & akses

> 🧭 Tahap: FE · Lanjut: [A2](#cell-a2)

| Route (`routes.ts:151-212`) | Komponen | `meta.menu_key` |
|---|---|---|
| `/hr/payroll/parameter-groups` | `ParamGroupView.vue` | `hr.payroll.parameter-groups` |
| `/hr/payroll/parameters` | `ParamItemView.vue` | `hr.payroll.parameters` |
| `/hr/payroll/schemes` · `/schemes/new` · `/schemes/:id` | `SchemeListView` / `SchemeFormView` | `hr.payroll.schemes` |
| `/hr/payroll/variables` | `VariableView.vue` | `hr.payroll.variables` |
| `/hr/payroll/slips` · `/slips/new` · `/slips/:id` | `SlipListView` / `SlipFormView` / `SlipDetailView` | `hr.payroll.slips` |
| `/hr/report/payroll-recap` | `PayrollRecapReportView.vue` | `hr.report.payroll-recap` |

Peran (komentar `seed-menu-hr-payroll.sql`): ADM/ADMIN = parameter penuh; GA/SPVGA/SPVADM = parameter view+detail; slip: ADM/ADMIN/SPVKEU/SPVGA view+detail+tambah, GA & STAFF view+detail **own-only**; rekap view untuk ADM/ADMIN/GA/SPVGA/SPVKEU; **SPVGA** memegang approver `hr.approval.payroll_param` dan `hr.approval.salary_slip`.
Tier data slip: `payroll_tier_for` (`bff-api/.../hr/payroll.py:53`) — `full` = ADM/ADMIN/GA/SPVGA/SPVKEU/SPVADM, selain itu `self`. Gating tombol FE kosmetik; BFF 403 `MENU_DENIED`.

<a id="cell-a2"></a>
### Cell A2 · Layar & field

> 🧭 Tahap: FE · Dari: [A1](#cell-a1) · Lanjut: [A3](#cell-a3), [A4](#cell-a4)

| Layar | Field (`v-model`) | Tipe | Wajib | Validasi FE | Payload |
|---|---|---|---|---|---|
| Grup (`ParamGroupView.vue:45`) | ID Grup, Keterangan | string | ID saat create | ID ≤ 20 | `parameter_group_id`, `description` |
| Komponen (`ParamItemView.vue:108`) | Grup, Nama, Arah (`M`/`P`/`M;P`), Tipe (`F`/`P`/`R`), Nilai default, Periode (`H`/`B`/`I`), Rumus default, Aktif | enum/number/string | Nama, Grup | – | `parameter_group_id`, `parameter_name`, `description`, `item_type`, `default_value`, `period`, `default_formula`, `is_active` |
| Rencana gaji (`SchemeFormView.vue:129`) | Nama, Jabatan (`/api/hr/master/positions`), Aktif, daftar item (maks 60: nama, arah, tipe, nilai, rumus, aktif, `item_id`) | – | Nama, Jabatan, ≥ 1 item | – | `scheme_name`, `position_id`, `is_active`, `items[]` |
| Variabel (`VariableView.vue:45`) | Kode, Nilai, Keterangan | string/number | Kode, Nilai | nilai ≥ 0 (`parseAmount`) | `code`, `value`, `description` |
| Slip (`SlipFormView.vue`) | Karyawan, Skema, Bulan, Tahun, Keterangan, tabel item (nilai/centang boleh diubah) | – | semua kecuali Keterangan | – | `employee_id`, `salary_scheme_id`, `month_period`, `year_period`, `description`, `items[]` |

<a id="cell-a3"></a>
### Cell A3 · Lookup & kalkulasi pratinjau

> 🧭 Tahap: FE · Dari: [A2](#cell-a2) · Lanjut: [A4](#cell-a4)

| GET/POST (BFF) | Dipakai untuk | Rujukan FE |
|---|---|---|
| `GET /api/hr/payroll/slips/lookups/employees` | opsi karyawan slip (tanpa pencarian; api memotong 50) | `SlipFormView.vue:51` `loadEmployees` |
| `GET /api/hr/payroll/slips/lookups/schemes` | skema untuk karyawan terpilih | idem |
| `POST /api/hr/payroll/slips/calculate-preview` | hitung item skema aktif (tidak menulis apa pun) | `SlipFormView.vue:98` `calculate` |
| `GET /api/hr/master/positions` | jabatan pada form rencana | `SchemeFormView.vue:54` |

<a id="cell-a4"></a>
### Cell A4 · Ajukan (payload)

> 🧭 Tahap: FE → SIMPAN · Dari: [A2](#cell-a2), [A3](#cell-a3) · Lanjut: [B1](#cell-b1)

Pola: `usePayrollSubmit` (loading → toast "Diajukan, menunggu otorisasi SPVGA" → `finally`). Semua mutasi parameter membalas `201` dengan submission `PENDING`.

```json
// POST /api/hr/payroll/parameter-groups            (create grup)
{ "parameter_group_id": "TUNJ", "description": "Tunjangan" }
// PATCH /api/hr/payroll/parameters/{id}/status     (set_status — ParamItemView.toggleStatus :135)
{ "is_active": "F" }
// POST /api/hr/payroll/schemes                      (create rencana, SchemeFormView.save :129)
{ "scheme_name": "Staf Level 1", "position_id": "STAFF", "is_active": "T",
  "items": [ { "item_id": null, "item_name": "Gaji Pokok", "description": "M", "item_type": "R",
               "item_value": 0, "formula": "GP", "is_active": "T" } ] }
// POST /api/hr/payroll/variables                    (create variabel)
{ "code": "UML", "value": 25000, "description": "Uang makan lembur" }
// POST /api/hr/payroll/slips                        (SlipFormView.save :116 — items dari hasil preview)
{ "employee_id": "EMP-0001", "salary_scheme_id": 12, "month_period": 11, "year_period": 2026, "description": null,
  "items": [ { "salary_item_scheme_id": 301, "item_name": "Gaji Pokok", "direction": "M", "item_value": 5000000, "is_active": "T" } ] }
```

Catatan FE: edit grup (`ParamGroupView.vue:57`) mengirim `PUT {description}` **tanpa** `parameter_group_id` ([Catatan](#catatan-review) #1).

<a id="cell-a5"></a>
### Cell A5 · Daftar, detail, ekspor, rekap

> 🧭 Tahap: FE · Dari: [A1](#cell-a1)

Daftar memuat saat mount (`usePagedList`, default 25, pagination di atas). Detail slip (`SlipDetailView.vue:24`) + ekspor `GET /slips/{id}/export.xlsx` (`downloadBlob` :38) + cetak (:50). Rekap penggajian = laporan read-only (`PayrollRecapReportView`). Rekening bank slip ditampilkan **dimasker** (`****` + 4 digit akhir).

---

## Bagian B · Back End

<a id="cell-b1"></a>
### Cell B1 · BFF route

> 🧭 Tahap: SIMPAN · Dari: [A4](#cell-a4) · Lanjut: [B2](#cell-b2)

Prefix `/api/hr/payroll` (`bff-api/.../hr/payroll.py`). `_submit` (:147) memanggil api-python `POST /api/finance/monitoring/authorization/save-and-submit/` dengan body `{entity_type, module:"hr", payload}` dan query `user_id` (session) + `branch_code`. Master parameter global: `branch = resolve_branch(request, None)` (`_submit_param` :167). Audit best-effort `<entity>_submitted` (hanya `menu_key`, `submission_id`, kind/action/target).

| Rute | Gerbang | Aksi submission | Baris |
|---|---|---|---|
| `POST/PUT/DELETE /parameter-groups[/{id}]` | `hr.payroll.parameter-groups` tambah/edit/hapus | `hr_payroll_param` kind `group` | :188-215 |
| `POST/PUT/PATCH(status)/DELETE /parameters[/{id}]` | `hr.payroll.parameters` | kind `item` (PATCH status = `edit` pada menu) | :221-258 |
| `POST/PUT/PATCH(status)/DELETE /schemes[/{id}]` | `hr.payroll.schemes` | kind `scheme` | :264-307 |
| `POST/PUT/DELETE /variables[/{code}]` | `hr.payroll.variables` | kind `variable` | :313-338 |
| `GET /slips/lookups/*` | `hr.payroll.slips` tambah | – | :345-365 |
| `POST /slips/calculate-preview` | `hr.payroll.slips` tambah | – (baca) | :368 |
| `GET /slips`, `GET /slips/{id}`, `GET /slips/{id}/export.xlsx` | `hr.payroll.slips` view/detail | – (report-api untuk xlsx) | :378, :429, :434 |
| `POST /slips` | `hr.payroll.slips` tambah | `hr_salary_slip` create | :396-426 |
| `GET /recap*` | `hr.report.payroll-recap` view | – | :466-495 |

`create_slip` (:396-426) pra-cek karyawan via `/api/hr/employees/{id}` dengan `pii_tier=full` lalu memakai **cabang karyawan** sebagai `branch_code` submission. Model BFF: `GroupData` (:75, `parameter_group_id` wajib), `ItemData` (:80), `SchemeData` (:101), `VariableData` (:108, mengizinkan nilai negatif), `SlipItemIn` (:118), `SlipCreateIn` (:133).
Registrasi otorisasi: `_ENTITY_MENU` (menu pengaju per entity), `_ENTITY_APPROVER_MENU` (SPVGA), `_PAYROLL_PARAM_KIND_MENU` (menu pengaju per kind), `_ENTITY_VIEW_NEEDS_WRITE` — lihat [00-authorization B10](../finance/00-authorization.md#cell-b10).

<a id="cell-b2"></a>
### Cell B2 · Model input & kanonikalisasi

> 🧭 Tahap: SIMPAN · Dari: [B1](#cell-b1) · Lanjut: [B3](#cell-b3)

Parameter: `canonicalize_param` (`authorization.py:192`) → `{kind, action, target_id, data}`; kolom di luar daftar dibuang. Konstanta (`schema.py:16-26`): arah `M|P|M;P`, tipe item `F|P|R`, periode `H|B|I`, aktif `T|F`, maks 60 item/skema, formula ≤ 200, nominal ≤ 1e12, tahun ≥ 2000.

| kind | Field kanonik (`data`) | Aturan |
|---|---|---|
| `group` (:222) | `parameter_group_id` (≤20, `[A-Za-z0-9_-]`), `description` (≤200) | edit: ID tak boleh diubah |
| `item` (:233) | `parameter_group_id`, `parameter_name` (≤100, wajib), `description` (arah), `item_type` (def `F`), `default_value` (def 0), `period` (def `B`), `default_formula`, `is_active` (def `T`) | rumus divalidasi parser |
| `scheme` (:246) | `scheme_name` (≤50), `position_id` (upper), `is_active`, `items[]` (1–60; `item_id` null = baru; nama ≤50; `item_id` ganda ditolak) | rumus tiap item divalidasi |
| `variable` (:278) | `code` (≤10), `value` (≥ 0), `description` (≤60) | edit: kode tak boleh diubah |
| slip `parse_slip_input` (:615) | `employee_id` (upper, ≤20), `salary_scheme_id`, `month_period` 1–12, `year_period` 2000…tahun+1, `description` (≤200), `items[]` (≤100; baris dummy ringkasan seperti "TOTAL PENDAPATAN"/"GAJI BERSIH" atau `salary_item_scheme_id` kosong dibuang; ganda → 422) | `action` selain `create` → 422 "…terkunci…" |

`set_status` hanya untuk `item` dan `scheme`. `delete`: `data = {}`.

<a id="cell-b3"></a>
### Cell B3 · Validasi & hold guard

> 🧭 Tahap: SIMPAN · Dari: [B2](#cell-b2) · Lanjut: [B4](#cell-b4)

```python
# param_submit_guard (authorization.py:431-453) — dipanggil sebelum submission dipersist
canon = canonicalize_param(payload)                                   # B2
async with transaction() as conn:
    SELECT pg_advisory_xact_lock(hashtext('hr_payroll_param:<kind>:<c|e>:<IDENT>'))     # param_lock_key :304
    if _pending_param(conn, canon, exclude_submission_id):            # B3.a
        raise 409 PENDING_SUBMISSION
    canon = _validate_param_db(conn, canon)                            # B3.b
    payload.clear(); payload.update(canon)                             # payload kanonik yang dipersist

# slip_submit_guard (:748-771)
inp = parse_slip_input(payload)
SELECT pg_advisory_xact_lock(hashtext('hr_salary_slip:<EMP>:<YYYY-MM>'))                # slip_lock_key :659
if _pending_slip(conn, inp, exclude_submission_id): raise 409 PENDING_SUBMISSION        # B3.c
canon, emp = _resolve_slip(conn, inp, branch_code, fill_missing=True)                   # B3.d
payload.clear(); payload.update(canon)                                                  # item & total hasil server
```

```sql
-- B3.a  _pending_param (authorization.py:309-324)
SELECT s.id FROM otorisasi.submission s WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[])) AND s.payload->>'kind' = $3
  AND (s.payload->>'action' = 'create') = $4
  AND upper(COALESCE(NULLIF(s.payload->>'target_id',''), s.payload->'data'->>CAST($5 AS TEXT))) = $6 [AND s.id <> $7] LIMIT 1;
-- $1='hr_payroll_param' · $2={PENDING,PROCESSING} · $3=kind · $4=is_create · $5=kolom identitas (parameter_group_id|parameter_name|scheme_name|code) · $6=ident upper

-- B3.c  _pending_slip (:663-675)
SELECT s.id FROM otorisasi.submission s WHERE s.entity_type = $1 AND s.status = ANY(CAST($2 AS TEXT[]))
  AND upper(s.payload->>'employee_id') = $3 AND s.payload->>'month_period' = $4 AND s.payload->>'year_period' = $5 [AND s.id <> $6] LIMIT 1;
```

Validasi DB parameter `_validate_param_db` (:327-424), semua dengan `FOR UPDATE` pada baris target:

| kind / aksi | Pemeriksaan | Error |
|---|---|---|
| group create | `upper(parametergroupid)` belum ada | 409 `DUPLICATE` "ID grup parameter sudah digunakan." |
| group edit/delete | grup ada (`FOR UPDATE`); delete: tidak ada `salaryitemparameter` dengan grup itu | 404 `NOT_FOUND` / 409 `IN_USE` |
| item create/edit | grup ada; edit/delete: komponen ada; delete: tidak ada `salaryitemscheme` dengan `upper(salaryitemschemename) = upper(parametername)` (**kecocokan nama**, bukan FK) | 422 / 404 / 409 `IN_USE` |
| scheme create | `position` aktif (`status='A'`) | 422 "Jabatan tidak ditemukan atau tidak aktif." |
| scheme edit/delete | skema ada (`FOR UPDATE`); delete: tidak ada `salaryhistory` skema itu; edit: jabatan tak boleh berubah; `item_id` harus milik skema | 404 / 409 `IN_USE` / 422 |
| variable create | `upper(kode_parameter)` belum ada | 409 `DUPLICATE` "Kode variabel sudah digunakan." |
| variable edit/delete | baris `tipe_parameter='G'` ada | 404 |

**Slip** `_resolve_slip` (:678-744), `fill_missing=True` (guard):

1. `require_payroll_employee(..., for_update=True)` (karyawan aktif, cabang cocok) dan `require_scheme_for` (skema aktif untuk jabatan karyawan).
2. Duplikat periode: `SELECT 1 FROM personalia.salaryhistory WHERE employeeid=$1 AND monthperiod=$2 AND yearperiod=$3` → 409 `DUPLICATE` "Slip gaji untuk karyawan dan periode ini sudah ada."
3. Hitung item skema aktif oleh server (`compute_scheme_items`, [B6](#cell-b6)). Item dari klien **hanya** menimpa `item_value` (bila tidak null) dan `is_active`; item di luar skema → 422 "Item tidak termasuk dalam rencana gaji yang aktif."
4. Minimal satu item aktif; `net_salary ≥ 0` (422 "Gaji bersih tidak boleh negatif…"). Nominal tiap item dibatasi `|nilai| ≤ MAX_MONEY`.

<a id="cell-b4"></a>
### Cell B4 · Submission (persiapan otorisasi)

> 🧭 Tahap: SIMPAN · Dari: [B3](#cell-b3) · Lanjut: [B5](#cell-b5)

`save-and-submit` mem-persist `otorisasi.submission` (status `PENDING` — tanpa kode transaksi tidak ada cek limit, sehingga tidak pernah auto-AUTHORIZED) dan panggilan guard di atas ([00-authorization B3](../finance/00-authorization.md#cell-b3)). Persetujuan: `POST /api/otorisasi/submission/{id}/approve` oleh pemegang menu approver (`hr.approval.payroll_param` / `hr.approval.salary_slip`, aksi `edit` pada `finance.monitoring.authorization`) → `PROCESSING` → background dispatcher ([00-authorization B5](../finance/00-authorization.md#cell-b5), [B6](../finance/00-authorization.md#cell-b6)). Registrasi dispatcher: `register_defaults` `service.py:91-92` → `dispatch_param`, `dispatch_slip`; guard: `_HOLD_GUARD_PROVIDERS` :120-121. Seed `otorisasi.entity_config` (`seed-entity-config-hr-payroll.sql`): `hr_payroll_param`, `hr_salary_slip`, `menu_key=finance.monitoring.authorization`, level 1.

Tabel otorisasi yang ditulis (`otorisasi.submission`, `otorisasi.approval_log`) dijelaskan di [00-authorization](../finance/00-authorization.md).

<a id="cell-b5"></a>
### Cell B5 · Posting dispatcher

> 🧭 Tahap: SIMPAN · Dari: [B4](#cell-b4) · Lanjut: [B7](#cell-b7)

Semua dispatcher berjalan dalam **satu** `transaction()`: kunci advisory (`hashtext` sama dengan guard) → validasi ulang (`_validate_param_db` / `_resolve_slip(fill_missing=False)`) → tulis. Exception ⇒ rollback penuh → submission kembali `PENDING` + `dispatch_error`.

<a id="cell-b5-1"></a>
#### Cell B5.1 · `salaryitemparametergroup` (kind `group`)

```sql
-- B5.1  _write_group (authorization.py:488-501)
INSERT INTO personalia.salaryitemparametergroup (parametergroupid, description) VALUES ($1, $2);              -- create
UPDATE personalia.salaryitemparametergroup SET description = $2 WHERE parametergroupid = $1;                  -- edit
DELETE FROM personalia.salaryitemparametergroup WHERE parametergroupid = $1;                                  -- delete
```

| Kolom | Nilai | Asal |
|---|---|---|
| `parametergroupid` ($1) | `data.parameter_group_id` (create) / `target_id` dengan kapitalisasi DB (edit/delete) | payload kanonik |
| `description` ($2) | `data.description` | payload |

<a id="cell-b5-2"></a>
#### Cell B5.2 · `salaryitemparameter` (kind `item`)

```sql
-- B5.2  _write_item (:504-529)
INSERT INTO personalia.salaryitemparameter (salaryitemparameterid, parametername, isactive, description, itemvaluedefault,
  formuladefault, salaryitemperiod, salaryitemtypedefault, parametergroupid) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9);   -- create
UPDATE personalia.salaryitemparameter SET parametername=$2, isactive=$3, description=$4, itemvaluedefault=$5, formuladefault=$6,
  salaryitemperiod=$7, salaryitemtypedefault=$8, parametergroupid=$9 WHERE salaryitemparameterid=$1;                  -- edit
UPDATE personalia.salaryitemparameter SET isactive=$2 WHERE salaryitemparameterid=$1;                                  -- set_status
DELETE FROM personalia.salaryitemparameter WHERE salaryitemparameterid=$1;                                             -- delete
```

| Kolom | Nilai | Asal |
|---|---|---|
| `salaryitemparameterid` ($1) | create: `_next_ids(conn,'salaryitemparameter')`; selain itu `target_id` | generator [B5.9](#cell-b5-9) |
| `parametername` ($2) | `data.parameter_name` | payload |
| `isactive` ($3) | `data.is_active` | payload |
| `description` ($4) | arah `M`/`P`/`M;P` | payload |
| `itemvaluedefault` ($5) | `data.default_value` | payload |
| `formuladefault` ($6) | `data.default_formula` (varchar(200) *(DDL dev)*) | payload |
| `salaryitemperiod` ($7), `salaryitemtypedefault` ($8) | `data.period`, `data.item_type` | payload |
| `parametergroupid` ($9) | `data.parameter_group_id` (kapitalisasi DB) | payload tervalidasi |

<a id="cell-b5-3"></a>
#### Cell B5.3 · `salaryscheme` + `salaryitemscheme` (kind `scheme`)

```sql
-- B5.3a  _write_scheme create (:538-552)
INSERT INTO personalia.salaryscheme (salaryschemeid, salaryschemename, isactive, positionid) VALUES ($1,$2,$3,$4);
-- B5.3b  _INSERT_SCHEME_ITEM (:532-536) — per item
INSERT INTO personalia.salaryitemscheme (salaryitemschemeid, salaryitemschemename, description, isactive, itemvalue, formula, salaryitemtype, salaryschemeid)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8);
-- B5.3c  set_status / delete / edit (:553-591)
UPDATE personalia.salaryscheme SET isactive=$2 WHERE salaryschemeid=$1;                                      -- set_status
DELETE FROM personalia.salaryitemscheme WHERE salaryschemeid=$1;  DELETE FROM personalia.salaryscheme WHERE salaryschemeid=$1;   -- delete
UPDATE personalia.salaryscheme SET salaryschemename=$2, isactive=$3 WHERE salaryschemeid=$1;                 -- edit
--   item lama tak ada di payload → bila dipakai salaryitemhistory: UPDATE salaryitemscheme SET isactive='F' ; selain itu DELETE
--   item baru (item_id null) → B5.3b ; item ada → UPDATE salaryitemscheme SET name,description,isactive,itemvalue,formula,salaryitemtype WHERE id=$1 AND salaryschemeid=$8
```

| Kolom | Nilai | Asal |
|---|---|---|
| `salaryschemeid` | create: `_next_ids('salaryscheme')`; selain itu `target_id` | generator |
| `salaryschemename`, `isactive`, `positionid` | `scheme_name`, `is_active`, `position_id` (kapitalisasi DB; tak berubah saat edit) | payload |
| `salaryitemschemeid` | `_next_ids('salaryitemscheme', n)` | generator |
| `salaryitemschemename`, `description`, `isactive`, `itemvalue`, `formula`, `salaryitemtype` | `item_name`, arah, `is_active`, `item_value`, `formula`, `item_type` | payload |
| `salaryschemeid` ($8) | ID skema | server |

<a id="cell-b5-4"></a>
#### Cell B5.4 · `parameterglobal` (kind `variable`)

```sql
-- B5.4  _write_variable (:593-607) — tipe_parameter dipaksa 'G' oleh server
INSERT INTO personalia.parameterglobal (kode_parameter, tipe_parameter, nilai_parameter, deskripsi) VALUES ($1,'G',$2,$3);
UPDATE personalia.parameterglobal SET nilai_parameter=$2, deskripsi=$3 WHERE kode_parameter=$1 AND tipe_parameter='G';
DELETE FROM personalia.parameterglobal WHERE kode_parameter=$1 AND tipe_parameter='G';
```

| Kolom | Nilai | Asal |
|---|---|---|
| `kode_parameter` ($1) | `data.code` / `target_id` | payload |
| `tipe_parameter` | `'G'` | konstanta |
| `nilai_parameter` ($2) | `data.value` (≥ 0) | payload |
| `deskripsi` ($3) | `data.description` (≤ 60, `varchar(60)` *(DDL dev)*) | payload |

<a id="cell-b5-5"></a>
#### Cell B5.5 · `INSERT personalia.salaryhistory` (slip)

> Dari: B3.d · `dispatch_slip` (`authorization.py:790-822`)

```sql
-- B5.5
INSERT INTO personalia.salaryhistory (salaryhistoryid, salaryreceiveddate, workunit, position, description, salaryvalue, employeeid,
  salaryschemeid, monthperiod, yearperiod, created_by, approved_by, submission_id)
VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `salaryhistoryid` ($1) | `_next_ids(conn,'salaryhistory')` | generator |
| `salaryreceiveddate` ($2) | `datetime.now()` (waktu server aplikasi) | server |
| `workunit` ($3), `position` ($4) | `emp.work_unit_id`, `emp.position_id` saat dispatch | `employee` |
| `description` ($5) | `payload.description` | payload |
| `salaryvalue` ($6) | `totals.net_salary` (double precision) | dihitung (B6) |
| `employeeid` ($7) | `emp.employee_id` | payload tervalidasi |
| `salaryschemeid` ($8), `monthperiod` ($9), `yearperiod` ($10 `str`) | payload | payload |
| `created_by` ($11) | `user_id` pengaju | submission |
| `approved_by` ($12), `submission_id` ($13) | dari `_approval_meta` (:774-787): submission `PROCESSING` + approver `APPROVED` terakhir di `otorisasi.approval_log`; bisa NULL | otorisasi |

Constraint: `uq_personalia_salaryhistory_emp_period` (karyawan+bulan+tahun) dan `uq_salaryhistory_submission_id` (parsial) *(DDL dev; migrasi `personalia/006`)*.

<a id="cell-b5-6"></a>
#### Cell B5.6 · `INSERT personalia.salaryitemhistory`

```sql
-- B5.6  per item AKTIF saja (parity legacy)
INSERT INTO personalia.salaryitemhistory (salaryitemid, salaryitemvalue, salaryhistoryid, salaryitemschemeid, description) VALUES ($1,$2,$3,$4,$5);
```

| Kolom | Nilai | Asal |
|---|---|---|
| `salaryitemid` ($1) | `_next_ids('salaryitemhistory', n)` | generator |
| `salaryitemvalue` ($2) | `it.item_value` | payload kanonik |
| `salaryhistoryid` ($3) | ID B5.5 | server |
| `salaryitemschemeid` ($4) | `it.salary_item_scheme_id` | payload |
| `description` ($5) | arah `M`/`P`/`M;P` (varchar(10)) | skema |

<a id="cell-b5-7"></a>
#### Cell B5.7 · `UPDATE personalia.employee.salaryhistoryid`

```sql
-- B5.7a
SELECT salaryhistoryid AS hid FROM personalia.salaryhistory WHERE employeeid=$1
ORDER BY CAST(yearperiod AS INTEGER) DESC, monthperiod DESC, salaryhistoryid DESC LIMIT 1;
-- B5.7b  hanya bila hid == slip baru (periode terbaru)
UPDATE personalia.employee SET salaryhistoryid = $1 WHERE employeeid = $2;
```

<a id="cell-b5-8"></a>
#### Cell B5.8 · Slip: pemeriksaan ulang di dispatcher

`_resolve_slip(fill_missing=False, expected_totals=payload.totals)`: item = isi payload; setiap `salary_item_scheme_id` harus masih ada pada `repo.scheme_items_all` (else 409 `STALE_PAYLOAD` "Item slip tidak lagi termasuk dalam rencana gaji."); `gross_total`/`deduction_total`/`net_salary` dihitung ulang dari item dan harus sama dengan `payload.totals` (else 409 `STALE_PAYLOAD`); duplikat periode dicek ulang (409 `DUPLICATE`). **Formula tidak dievaluasi ulang.**

<a id="cell-b5-9"></a>
#### Cell B5.9 · Generator ID (`_next_ids`, `authorization.py:456-472`)

```python
SELECT pg_advisory_xact_lock(8_007_000 + indeks_alias)       # alias: salaryhistory, salaryitemhistory, salaryitemparameter, salaryscheme, salaryitemscheme
current = SELECT COALESCE(MAX(<pk>),0) FROM <tabel>
val = SELECT nextval('<seq>'); if val <= current: val = current+1; SELECT setval('<seq>', val, true)
```

<a id="cell-b6"></a>
### Cell B6 · Kalkulasi slip & formula engine

> 🧭 Tahap: Referensi · Dari: [A3](#cell-a3), [B3](#cell-b3)

`calculate-preview` (`service.calculate_preview` :284) dan guard memakai `compute_scheme_items` (:133) → `load_variables` (:79) + `compute_item_value` (:101).

| Variabel | Sumber |
|---|---|
| `GP`, `bk`, `tk`, `mk` | gaji pokok & masa kerja dari `employee` (`EMPLOYEE_PAYROLL_SQL`) |
| `HE`, `HTE`, `Rk` | agregat kehadiran per periode (`ATTENDANCE_AGG_SQL`) |
| `OT1`…`OT5`, `OTT` | `overtime1..5`, `SUM(totalovertime)` kehadiran |
| `UML`, parameter lain | `personalia.parameterglobal` tipe `'G'` (`VARIABLE_SQL`) |
| `SPK`, `KS`, `JBT` (string) | status/kelas/jabatan karyawan |

Formula (`formula.py`): dialek legacy (`;` pemisah cabang, `kondisi:ekspresi`, sufiks `Rb`), fungsi `int/min/max`, **parser AST** (tanpa `eval`), batas panjang 200, kedalaman 20, node 100. `split_items` (:40): arah `M`→pendapatan, `P`→potongan, `M;P`→ **masuk keduanya**; `net = gross − deduction`. Nilai uang dibulatkan `money()` (:29).

<a id="cell-b7"></a>
### Cell B7 · Hasil & error

> 🧭 Tahap: HASIL · Dari: [B5](#cell-b5)

| Kondisi | HTTP / kode | Data DB | Respons |
|---|---|---|---|
| Pengajuan parameter/slip valid | `201` | +1 `otorisasi.submission` PENDING; tabel `salary*` belum berubah | submission |
| Payload tak valid | `422 VALIDATION_ERROR` | – | pesan field |
| Objek sama masih PENDING/PROCESSING | `409 PENDING_SUBMISSION` | – | – |
| ID/kode ganda | `409 DUPLICATE` | – | – |
| Dipakai (grup/komponen/skema) | `409 IN_USE` | – | – |
| Slip periode sudah ada | `409 DUPLICATE` "Slip gaji untuk karyawan dan periode ini sudah ada." | – | – |
| Dispatch: payload kedaluwarsa | `409 STALE_PAYLOAD` | submission → PENDING + `dispatch_error` | – |
| Approve OK | – | tabel target ditulis (B5), submission AUTHORIZED | – |
| Dispatch error | – | rollback tabel target; PENDING + `dispatch_error` | – |
| Bukan pemegang menu | `403 MENU_DENIED` | – | – |

---

## Matriks skenario → data terbentuk

| Skenario | `otorisasi.submission` | `salaryitemparametergroup` | `salaryitemparameter` | `salaryscheme` | `salaryitemscheme` | `parameterglobal` | `salaryhistory` | `salaryitemhistory` | `employee` |
|---|---|---|---|---|---|---|---|---|---|
| Ajukan (semua jenis) | I | – | – | – | – | – | – | – | – |
| Approve grup create/edit/delete | U | I/U/D | – | – | – | – | – | – | – |
| Approve komponen create/edit/set_status/delete | U | – | I/U/U/D | – | – | – | – | – | – |
| Approve rencana create | U | – | – | I | I × n | – | – | – | – |
| Approve rencana edit | U | – | – | U | I/U/D (atau `isactive='F'` bila dipakai riwayat) | – | – | – | – |
| Approve rencana delete | U | – | – | D | D × n | – | – | – | – |
| Approve variabel create/edit/delete | U | – | – | – | – | I/U/D | – | – | – |
| Approve slip | U | – | – | – | – | – | I × 1 | I × (item aktif) | U × 1 (bila periode terbaru) |
| Tolak submission | U (REJECTED) | – | – | – | – | – | – | – | – |
| Dispatch gagal | U (PENDING+error) | rollback | rollback | rollback | rollback | rollback | rollback | rollback | rollback |

---

## Keterlacakan

| Langkah | Cell | File:baris (relatif `apps_zakat/`) | SQL label |
|---|---|---|---|
| Route FE | A1 | `web-vue/src/modules/hr/routes.ts:151-212` | – |
| Submit FE | A4 | `usePayrollSubmit.ts`; `SlipFormView.vue:98,116`; `ParamItemView.vue:108,135`; `SchemeFormView.vue:129` | – |
| BFF submit | B1 | `bff-api/.../hr/payroll.py:147-186, 396-426` | – |
| Registrasi entity | B1/B4 | `bff-api/.../finance/monitoring.py:39-40, 73-74`; `api-python/.../monitoring/authorization/service.py:91-92, 120-121` | – |
| Kanonikalisasi | B2 | `payroll/authorization.py:192-293, 615-656` | – |
| Hold guard & validasi | B3 | `authorization.py:304-453, 659-771` | B3.a–d |
| Dispatcher parameter | B5.1–B5.4 | `authorization.py:475-607` | B5.1–B5.4 |
| Dispatcher slip | B5.5–B5.8 | `authorization.py:774-822` | B5.5–B5.7 |
| Generator ID | B5.9 | `authorization.py:456-472` | – |
| Kalkulasi & formula | B6 | `payroll/service.py:29-284`; `payroll/formula.py`; `payroll/repo.py:42-114` | – |
| DDL & seed | – | `personalia/006_hr_payroll_guards.sql`; `seed-entity-config-hr-payroll.sql`; `seed-menu-hr-payroll.sql` | – |

---

## Catatan review

Bukti `file:baris` dari kode; *(DDL dev)* diverifikasi read-only ke `mziss_laz_dev`. Belum diuji E2E; produksi belum dicek.

| # | Temuan | Bukti | Dampak |
|---|---|---|---|
| 1 | ⚠ **Edit grup parameter dari UI tidak mungkin berhasil.** FE mengirim `PUT {description}` tanpa `parameter_group_id`, sedangkan model BFF `GroupData.parameter_group_id` wajib | `ParamGroupView.vue:57`; `payroll.py:75-77, 205-210` | 422 setiap kali edit grup |
| 2 | ⚠ **Lookup karyawan slip terpotong 50.** FE tidak mengirim pencarian; BFF meneruskan `limit` tetapi api-python mengabaikannya (default 50) | `SlipFormView.vue:51`; `payroll.py:345-365`; `service.py:243` | Karyawan di luar 50 pertama tidak dapat dipilih |
| 3 | ⚠ **`OT1`–`OT5` selalu 0.** Kehadiran tidak menulis `overtime1..5` (lihat [04 #3](04-attendance.md#catatan-review)); hanya `OTT` bermakna | `payroll/repo.py:96`; `attendance/repo.py` | Formula lembur berbasis `OT1–OT5` menghasilkan 0 |
| 4 | ⚠ **Dispatcher slip tidak menghitung ulang formula** (docstring `authorization.py:6-8` menyebut "menghitung ulang"; hanya validasi keanggotaan item + konsistensi total vs payload). Perhitungan formula terjadi di guard & pratinjau | `authorization.py:717-738` | Perubahan variabel antara submit dan approve tidak tercermin |
| 5 | ⚠ **Maker dapat menimpa nilai item slip** (batas hanya `|nilai| ≤ MAX_MONEY`); tidak dibandingkan dengan hasil formula | `authorization.py:712-714` | Approver satu-satunya kontrol nilai |
| 6 | ⚠ **Himpunan role berbeda**: payroll `_FULL_ROLES` 6 role vs HR 4 role (ADM/ADMIN/GA/SPVGA); `create_slip` memaksa `pii_tier=full` saat pra-cek karyawan | `payroll.py:53, 396-426`; `hr/_common.py:90-103` | Perilaku tier tidak seragam antar sub-modul |
| 7 | ⚠ **`UML`**: kehadiran memakai `>20:00`, payroll `hour >= 20` dan mengabaikan Lembur1 | `payroll/repo.py:96`; `attendance/repo.py` | Selisih definisi lembur malam |
| 8 | ⚠ **Cek `IN_USE` komponen berdasar kecocokan nama** (`salaryitemschemename`), bukan FK | `authorization.py:391-394` | Komponen yang diganti nama dapat lolos hapus / salah blok |
| 9 | ⚠ **Variabel negatif**: BFF `VariableData` mengizinkan; api `_num` menolak; FE menolak | `payroll.py:108`; `authorization.py:288` | Inkonsistensi (aman: ditolak di api) |
| 10 | ℹ **Item `M;P`** dihitung di pendapatan **dan** potongan | `service.py:40` | Sesuai parity legacy |
| 11 | ℹ `get_slip` menjumlah total dari item, bukan `salaryvalue`; `salaryvalue` double precision | `service.py:336` | Dapat selisih pembulatan |
| 12 | ℹ `salaryreceiveddate = datetime.now()` (waktu server, saat dispatch, bukan saat pengajuan/periode) | `authorization.py:805` | – |
