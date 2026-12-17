# Kontrak Fase B — Grup 7 Penggajian (`hr`, Zakat) — MENGGANTIKAN specs.md §3–§5 bila bertentangan

Keputusan terkunci: K1=K6 (Kesehatan/Reimburse **ditunda**, tidak diimplementasi), K2=K4 (parameter & slip lewat
`save-and-submit`), K3=K5, K4 (tanpa GL), K5 (AST whitelist), K6=K9 (INNER JOIN), K10 (print HTML + xlsx `safe_cell()`).
Zakat saja. Rentang: `sort_order` 1141–1159 (+512), migrasi `personalia/006_*.sql`.

## 1. Entity otorisasi (core generik `finance/monitoring/authorization`)

| entity_type | module | approver menu | hold guard | dispatcher |
|---|---|---|---|---|
| `hr_payroll_param` | `hr` | `hr.approval.payroll_param` (SPVGA, sudah di-seed) | `app.modules.hr.payroll.authorization:param_submit_guard` | `dispatch_param` |
| `hr_salary_slip` | `hr` | `hr.approval.salary_slip` (BARU, sort_order 512, group `HR & Kepegawaian / Otorisasi`, SPVGA saja) | `...:slip_submit_guard` | `dispatch_slip` |

Tanpa `ENTITY_TRANSACTION_CODE` (tidak pernah bypass limit → selalu PENDING). Maker ≠ approver ditegakkan core.
Submit guard: validasi penuh di server → **mengganti** isi payload dengan payload kanonik (kolom klien/meta dibuang;
untuk slip: item & total DIHITUNG ULANG server dan dipersist di payload). Dispatcher menghitung ulang lagi sebelum menulis
(satu transaksi). Hold: satu submission PENDING/PROCESSING per objek (advisory lock; `lock_key`) → 409.
Pola acuan: `hr/employees/authorization.py` (Grup 5) + `generalaffair/assets/authorization.py`.

### Payload `hr_payroll_param` (kanonik)
```
{ "kind": "group"|"item"|"scheme"|"variable",
  "action": "create"|"edit"|"delete"|"set_status",
  "target_id": str|int|null,            # group_id | parameter_id | scheme_id | variable code; null saat create
  "data": {...} }
```
- group: `{parameter_group_id (≤20), description (≤200)}`
- item: `{parameter_group_id, parameter_name (≤100), description: "M"|"P"|"M;P", item_type: "F"|"P"|"R", default_value, period: "H"|"B"|"I", default_formula|null (≤200, divalidasi AST), is_active: "T"|"F"}`
- scheme: `{scheme_name (≤50), position_id, is_active, items:[{item_id|null, item_name (≤50), description: "M"|"P"|"M;P", item_type, item_value, formula|null, is_active}]}` (≤60 item)
- variable: `{code (≤10), value, description (≤60)}` — server memaksa `tipe_parameter='G'`
- `set_status`: `data={is_active:"T"|"F"}`; `delete`: `data={}`. Delete ditolak 409 bila masih dirujuk (grup→item, skema→`salaryhistory`, item→dipakai skema).
Dispatcher memakai `nextval('personalia.seq_salaryitemparameter|seq_salaryscheme|seq_salaryitemscheme')`.

### Payload `hr_salary_slip` (kanonik)
```
{ "action": "create",
  "employee_id": str, "salary_scheme_id": int, "month_period": 1..12, "year_period": int(4 digit), "description": str|null,
  "items": [{"salary_item_scheme_id": int, "item_name": str, "direction": "M"|"P"|"M;P", "item_value": number, "is_active": "T"|"F"}],
  "totals": {"gross_total": number, "deduction_total": number, "net_salary": number} }   # dihitung server
```
Tidak ada aksi edit slip yang sudah tercatat: slip terotorisasi **terkunci** (tidak ada jalur ubah → perbaikan = submission REJECTED→revisi
sebelum AUTHORIZED; setelah itu 409). Duplikat `(employee_id, month, year)` → 409 (cek di guard & dispatcher; unique index di DB).
Item `M;P` masuk pendapatan **dan** potongan; baris dummy ringkasan dibuang; `item_value` tidak boleh negatif/NaN/Inf (422).
Dispatcher: INSERT `salaryhistory` (+`created_by`=maker, `approved_by`=approver, `submission_id`) + `salaryitemhistory`, `UPDATE employee.salaryhistoryid`
(hanya bila periode ini terbaru). `SalaryReceivedDate` diset server. Nominal gaji TIDAK boleh masuk log / audit_log.

## 2. Endpoint BFF (`/api/hr/...`, semua via `shared/api/client.ts`; envelope `{data, meta}`; list `{data, pagination, meta}`)

Baca langsung (BFF → api-python `/hr/payroll/...`). Tulis **tidak** punya endpoint api-python langsung — BFF memanggil
`POST /api/finance/monitoring/authorization/save-and-submit/` dengan entity di atas; respons `{data:{submission_id, status}}` (UI: toast "diajukan, menunggu otorisasi SPVGA").

| Method | Path | Menu (aksi) |
|---|---|---|
| GET | `/api/hr/payroll/parameter-groups` (`search,page,page_size`) | `hr.payroll.parameter-groups` view |
| POST / PUT `/{group_id}` / DELETE `/{group_id}` | idem | tambah / edit / hapus → submit `kind=group` |
| GET `/api/hr/payroll/parameters` (`search,group_id,is_active,period`) | `hr.payroll.parameters` view |
| POST / PUT `/{id}` / PATCH `/{id}/status` / DELETE `/{id}` | idem | tambah / edit / edit / hapus → `kind=item` |
| GET `/api/hr/payroll/schemes`, GET `/schemes/{id}` | `hr.payroll.schemes` view / detail |
| POST / PUT `/{id}` / PATCH `/{id}/status` / DELETE `/{id}` | idem | tambah / edit / edit / hapus → `kind=scheme` |
| GET `/api/hr/payroll/variables` | `hr.payroll.variables` view |
| POST / PUT `/{code}` / DELETE `/{code}` | idem | tambah / edit / hapus → `kind=variable` |
| GET `/api/hr/payroll/slips/lookups/employees`, `/lookups/schemes?position_id=` | `hr.payroll.slips` tambah (tanpa `basic_salary`/`account_no`) |
| POST `/api/hr/payroll/slips/calculate-preview` | `hr.payroll.slips` tambah |
| POST `/api/hr/payroll/slips` | `hr.payroll.slips` tambah → submit `hr_salary_slip` |
| GET `/api/hr/payroll/slips` (`search,month,year,branch_code,page,page_size`) | `hr.payroll.slips` view |
| GET `/api/hr/payroll/slips/{id}` | `hr.payroll.slips` detail |
| GET `/api/hr/payroll/slips/{id}/export.xlsx` | `hr.payroll.slips` detail → stream report-api |
| GET `/api/hr/report/payroll-recap` (`month,year` wajib; `branch_code,work_unit,page,page_size`) | `hr.report.payroll-recap` view |
| GET `/api/hr/report/payroll-recap/export.xlsx` | idem |

Aturan BFF: urutan route — path statis (`lookups/*`, `calculate-preview`) sebelum `/{id}`; `quote(val, safe="")` untuk path param string;
`resolve_branch`/`branch_scope` di semua endpoint; blokir POST/PUT `/api/finance/monitoring/authorization/submission/` langsung untuk kedua entity
(ikuti pola Grup 5/Grup 1 di `monitoring.py`); `_ENTITY_MENU` (`hr_payroll_param`→`hr.payroll.parameters`, `hr_salary_slip`→`hr.payroll.slips`),
`_ENTITY_APPROVER_MENU` (`hr.approval.payroll_param` / `hr.approval.salary_slip`), `_ENTITY_VIEW_NEEDS_WRITE` += kedua entity (payload gaji = PII; sub-key per kind
untuk `hr_payroll_param`: RBAC submit = menu sub-key sesuai `kind` + aksi). AuditWriter hanya metadata (id, periode, kind, action) — **tanpa nominal/rekening**.
`pii_tier` dari session: role `ADM/ADMIN/GA/SPVGA/SPVKEU/SPVADM` → `full`; selain itu (STAFF dll.) → `self` (query `viewer_user_id` dari session).
Tier `self`: slip hanya milik `employee` yang di-map `personalia.logincorporate`; fail-closed tanpa mapping (list kosong, detail 404); ID orang lain → 404.
api-python hanya menerima `scope_branch` (dari `resolve_branch`/`branch_scope`), `pii_tier`, `viewer_user_id` sebagai query param (pola `hr/access.py`).

### Respons slip (English snake_case)
- list row: `{salary_history_id, employee_id, employee_name, work_unit, position, month_period, year_period, scheme_name, net_salary, received_date}` (tanpa `account_no`)
- detail: row di atas + `description, branch_code, account_no_masked ("****1234"), income_items[], deduction_items[], totals{gross_total,deduction_total,net_salary}, created_by, approved_by`; item `{salary_item_scheme_id, item_name, direction, item_value}`
- preview: `{income_items[], deduction_items[], totals{...}, variables{...}}` (item sama + `is_active`)
- recap row: lihat specs §5.3 (field `basic_salary … net_salary`); `summary` total per kolom. Bug legacy diperbaiki (Zakat tak menimpa Potongan QH; QH tidak di gross; GP selalu di gross).

## 3. Mesin formula (`hr/payroll/formula.py`, K5) — **dilarang** `eval`/`exec`/`compile`/atribut/subscript/call bebas
- Parse dialek legacy (pelajari `docs/legacy-apps/personalia/scripts/ParameterHitunganGaji.py` + formula nyata di `personalia.salaryitemscheme`/`salaryitemparameter` dev, read-only): cabang `;`, `kondisi:ekspresi`, `=`/`<`/`>`, sufiks `Rb`, konstanta string untuk `SPK`/`KS`/`JBT`.
- Pre-normalisasi aman → `ast.parse(mode="eval")` → validator node whitelist: `Expression, BinOp(+ - * /), UnaryOp(+ -), Constant(int/float; str hanya di Compare), Name∈{GP,HE,HTE,mk,bk,tk,Rk,OT1..OT5,OTT,UML,SPK,KS,JBT}, Compare(Eq,Lt,Gt,LtE,GtE)`, `Call` hanya nama fungsi aman yang benar-benar dipakai legacy (mis. `int`,`min`,`max`) dengan argumen tervalidasi.
- Batas: panjang ≤ 200 karakter, kedalaman ≤ 20, jumlah node ≤ 100, hasil harus finite (div-by-zero → 422 pesan aman); pesan error tidak membocorkan internal.
- Variabel dihitung dari `employee` (basicsalary, rank, status, entry date), `individu.marital`, `attendance` periode bulan slip (H/T, OT1..5, OTT, UML jam ≥ 20); `Cuti`/`reimburse`/`PLAFOND` tetap nonaktif.
- Tes wajib: valid, invalid, jahat (`__import__('os')`, `().__class__`, `a.b`, `a[0]`, `lambda`, comprehension, f-string, terlalu panjang/dalam, nama tak terdaftar, `exec`).

## 4. DB (`infra/db/migrations/personalia/006_hr_payroll_guards.sql`, Zakat saja, idempoten, `CAST(x AS t)` bukan `::`)
- Pre-check duplikat sebelum unique index `uq_personalia_salaryhistory_emp_period (employeeid, monthperiod, yearperiod)` (dev: 0 duplikat) — gunakan `DO $$` yang gagal dengan pesan jelas bila ada duplikat.
- Index `salaryitemhistory(salaryhistoryid)`, `salaryitemscheme(salaryschemeid)`, `salaryhistory(employeeid)`.
- Kolom `salaryhistory`: `created_by VARCHAR(50)`, `approved_by VARCHAR(50)`, `submission_id BIGINT` (nullable; data historis tetap NULL). **Tidak** ada `auth_status` (otorisasi via `otorisasi.submission`).
- Sinkronisasi sequence aman (`setval` ke `GREATEST(max(pk), last_value)`) untuk `seq_salaryhistory/salaryitemhistory/salaryitemparameter/salaryscheme/salaryitemscheme`.
- CHECK `salaryitemhistory`/`salaryitemscheme` nilai non-negatif **hanya bila 0 baris dev melanggar** (verifikasi read-only dulu; jika ada pelanggar, lewati dan catat).
- DWH `infra/db/migrations/dwh/v_hr_payroll_recap.sql` (`dwh.v_hr_payroll_recap`): salaryhistory JOIN employee JOIN individu (+ LEFT scheme/workunit/position/branchlocation) + agregasi `salaryitemhistory INNER JOIN salaryhistory` → kolom pada specs §5.3 + `branch_code, branch_name, work_unit_id`; tanpa `identitynumber`/`accountno`.
- JANGAN apply ke DB mana pun.

## 5. Seed (Zakat, `isf_auth_zakat_dev` dulu; idempoten; pola `seed-menu-hr-employee-career.sql`)
`infra/db/migrations/seed/seed-menu-hr-payroll.sql`:
| menu_key | label | group_label | route_path | sort_order | roles |
|---|---|---|---|---:|---|
| `hr.payroll.parameter-groups` | Grup Parameter Gaji | HR / Penggajian | `/hr/payroll/parameter-groups` | 1141 | ADM,ADMIN all(view,detail,tambah,edit,hapus); GA,SPVGA,SPVADM view+detail |
| `hr.payroll.parameters` | Komponen Gaji & Tunjangan | HR / Penggajian | `/hr/payroll/parameters` | 1142 | idem |
| `hr.payroll.schemes` | Rencana Gaji & Tunjangan | HR / Penggajian | `/hr/payroll/schemes` | 1143 | idem |
| `hr.payroll.variables` | Variabel Penggajian | HR / Penggajian | `/hr/payroll/variables` | 1144 | idem |
| `hr.payroll.slips` | Slip & Riwayat Penggajian | HR / Penggajian | `/hr/payroll/slips` | 1145 | ADM,ADMIN,SPVKEU,SPVGA: view,detail,tambah; GA: view,detail; **STAFF: view,detail** (own-only di server) |
| `hr.report.payroll-recap` | Laporan Rekap Gaji Karyawan | HR / Laporan | `/hr/reports/payroll-recap` | 1146 | ADM,ADMIN,GA,SPVGA,SPVKEU: view |
| `hr.approval.salary_slip` | Otorisasi Slip Gaji | HR & Kepegawaian / Otorisasi | (tanpa halaman) | 512 | SPVGA: view,detail,edit |
Cek label `group_label` terhadap seed Grup 5 lalu samakan konvensi. `seed-entity-config-hr-payroll.sql` → baris `otorisasi.entity_config` untuk `hr_payroll_param` & `hr_salary_slip` di DB **bisnis** `mziss_laz_dev` (ikuti `seed-entity-config-hr-employee.sql`).
Slip tidak punya route approve sendiri; keputusan lewat halaman Otorisasi finance.

## 6. FE (`modules/hr/views/payroll/`, `views/reports/`)
Route (English kebab-case): `/hr/payroll/{parameter-groups,parameters,schemes,schemes/new,schemes/:id/edit,variables,slips,slips/new,slips/:id}`, `/hr/reports/payroll-recap`; `meta.menu_key` (tanpa `as MenuKey`); append ke `menu.ts`/`routes.ts`/`menu-keys.ts` (jangan reorder).
Halaman: ParamGroupView, ParamItemView (panduan variabel `Rb`/`GP`/`HE`/`OTT`/`UML`/`SPK`/`KS` — tooltip akurat `Rb`), SchemeListView + SchemeFormView, VariableView, SlipListView, SlipFormView (preview server, net read-only, **tanpa v-html**, print HTML via `@media print` + tombol export xlsx), `PayrollRecapReportView` (no-fetch-on-mount, tombol Tampilkan, export disabled sampai ada data). Semua mutasi menampilkan toast "diajukan, menunggu otorisasi". Renderer payload otorisasi: `finance/components/authorization/payload/` (append `index.ts`) untuk kedua entity (tanpa menampilkan nominal ke role tanpa hak — renderer hanya dipakai pada detail yang sudah di-gate server).
Pagination `TablePagination` di atas (25), `dmy()`/`DateField`, Lucide icons, toast untuk semua async, `v-if` dengan `auth` store.

## 7. E2E `testing/api-e2e/e2e-hr-payroll.sh`
Env: `PASS`. Maker `ADMTEST`, approver `SPVGATEST`. Skenario: CRUD parameter via submit (PENDING) → approve oleh SPVGATEST → tercatat; formula jahat → 422; preview slip; submit slip → PENDING; duplikat → 409; self-approve → 403; approve oleh SPVGATEST → slip muncul di list; recap + export.xlsx; STAFF/ESS → SKIP dengan pesan jelas; tanpa mencetak nominal/DSN/password.
