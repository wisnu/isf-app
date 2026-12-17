# Specs: Penggajian (Payroll) & Kesehatan/Reimburse (`hr`, Portal Zakat)

- **Portal**: Zakat (`mziss_laz_dev` / `mziss_laz`, `isf_auth_zakat_dev` / `isf_auth_zakat`) — **JANGAN** terapkan ke `wakaf`
- **Domain Baru**: `hr` (HR & Kepegawaian)
- **Tipe**: Hybrid (Parameter & Skema Gaji + Kalkulasi & Workflow Slip Gaji + Laporan Rekap Excel + *Conditional* Plafond & Reimburse Kesehatan)
- **Legacy Ref**: `docs/legacy-apps/personalia/` (`menus/personalia.mnu`, `menus/Backup/personalia.mnu`, `dialogs/karyawan/{fPeragaanGrupParameter,fAdd/Edit/DeleteSalaryItemParameterGroup,fPeragaanItemParameter,fAdd/Edit/DeleteSalaryItemParameter,fPeragaanSalaryScheme,fAdd/Edit/ViewSalaryScheme,fAddSalaryHistory,fEditSalaryHistory2,fViewSalaryHistory2,fPeragaanSalaryHistory,fRekapGajiNew,fAdd/EditHealthReimburse,fOtorReimburse,fPeragaanReimburse*}`, `dialogs/parameter/{fPeragaanBaseSalary,fAdd/EditParamGajiPokok,QryPlafondKesehatan,fAddPlafondKesehatan,fPeragaanPlafondKesehatan,fGantiTahunKesehatan}`, `dialogs/master/{fPergaanTunjanganKesehatan,fAdd/EditTunjKesehatan}`, `scripts/{Penggajian,ParameterHitunganGaji,CetakSlip,PlafondKesehatan,Reimburse}.py`)
- **Tanggal**: 2026-12-06

---

## 1. Konteks

Memigrasikan seluruh modul **Penggajian (Payroll)** yang aktif di `menus/personalia.mnu` beserta penyiapan rancangan **Kesehatan & Reimburse** (*orphaned* dari menu aktif, terakhir ada di `menus/Backup/personalia.mnu`) ke domain baru **`hr`** di `apps_zakat` (`web-vue`, `bff-api`, `api-python`, `report-api`).

Cakupan fungsional:
1. **Parameter & Skema Gaji**: CRUD Grup Parameter (`salaryitemparametergroup`), Item Komponen Gaji (`salaryitemparameter`), Rencana Gaji per Jabatan (`salaryscheme` + `salaryitemscheme`), dan Variabel Penggajian (`parameterglobal` `tipe_parameter='G'`).
2. **Transaksi & Riwayat Penggajian**: pembuatan Slip Gaji (`salaryhistory` + `salaryitemhistory`) dengan mesin kalkulasi formula otomatis (membaca `employee.basicsalary`, status kawin, status karyawan, masa kerja, kehadiran `H`/`T`, lembur `OT1..OT5`/`OTT`, dan uang makan lembur `UML`), perubahan & riwayat slip, serta cetak slip.
3. **Laporan Rekap Gaji Karyawan**: laporan rekap gaji bulanan & export `.xlsx` melalui `report-api` dan DWH view `dwh.v_hr_payroll_recap`.
4. **Kesehatan & Reimburse *(Kondisional — lihat Keputusan K1)***: master tarif tunjangan (`healthreimbursement`), manajemen plafond tahunan karyawan & ganti tahun (`healthplafond`), pengajuan reimburse (aturan 90% dihitung server), otorisasi/penolakan klaim dengan penguncian saldo (`FOR UPDATE`), dan riwayat/export realisasi (`reimbursementrealization`).

---

## 2. Batas Domain, Integrasi & Isolasi Portal

- **Tidak menulis ke `core/` (`transaction.*`) / General Ledger**: Berdasarkan inspeksi legacy `docs/legacy-apps/personalia/` dan `core/`, Penggajian dan Reimburse Kesehatan legacy bersifat **internal `personalia.*`** (tidak memanggil `CreateJournal` maupun `ExternalTransaction`). Pembayaran gaji dan biaya amil dicatat terpisah di modul Keuangan (`530101`/`110111`). Lihat **Keputusan K4** untuk fase berikutnya.
- **Ketergantungan antar-grup `hr`**:
  - Membaca read-only `personalia.employee` (`basicsalary`, `rank`, `employeestatus`, `employeeentrydate`, `workunitid`, `positionid`), `personalia.individu` (`individuname`, `marital`, `branchcode`, `accountno`), `personalia.attendance` (`attendancestatus`, `overtime1..5`, `totalovertime`, `returntime`), dan `personalia.position`.
  - Resolusi self-service (jika diaktifkan pada K3) memakai pemetaan user ↔ `employeeid` (`personalia.logincorporate` / kolom mapping sesuai Grup 4).
- **Perbaikan Celah & Bug Legacy**:
  - Menghapus `eval()` (`ParameterHitunganGaji.py:216`) dan menggantinya dengan parser AST/whitelist yang aman.
  - Mengembalikan kontrol akses riwayat gaji yang sempat di-comment-out di `fPeragaanSalaryHistory_intr.py:20-24`.
  - Memperbaiki bug rekap gaji (`fRekapGajiNew_data.py`: kolom `Zakat` tertimpa, `Potongan QH` masuk ke `GajiKotor`, `JumlahPenghasilan` di Excel lupa `GP`), bug `CetakSlipGaji2` (hanya menjumlah baris terakhir), dan bug hard-delete penolakan reimburse.
- **Isolasi Portal**: Seluruh migrasi DDL, DWH view, seed `isf_auth`, router, dan UI **hanya** diterapkan pada portal **Zakat** (`mziss_laz[_dev]` & `isf_auth_zakat[_dev]`), **dilarang** diterapkan ke `wakaf`.

---

## 3. Arsitektur & Alur Data

```mermaid
flowchart LR
  UI["web-vue (:5173)<br/>modules/hr/views/{payroll,health,report}/*"] -->|shared/api/client.ts| BFF["bff-api (:7000)<br/>require_menu + resolve_branch<br/>+ branch_scope + session_json + AuditWriter"]
  BFF -->|internal_client + X-Internal-Token| API["api-python (:8000)<br/>modules/hr/{payroll,health_reimbursement}"]
  BFF -->|internal_client + stream_report_export| RPT["report-api (:8010)<br/>modules/hr/payroll_recap"]
  API --> DB[("mziss_laz<br/>personalia.{salary*,parameterglobal,<br/>health*,reimbursementrealization,employee,attendance}")]
  RPT --> DWH[("mziss_laz (dwh)<br/>dwh.v_hr_payroll_recap")]
  BFF --> AUTH[("isf_auth_zakat<br/>menu, role_menu_permission, audit_log")]
```

### 3.1 Alur Pembuatan, Kalkulasi & Otorisasi Slip Gaji

```mermaid
sequenceDiagram
  actor Maker as HR / Finance Maker (ADM / GA / SPVGA)
  actor Sup as Supervisor Approver (SPVGA / SPVKEU)
  participant Vue as web-vue
  participant BFF as bff-api
  participant API as api-python
  participant DB as mziss_laz

  Maker->>Vue: Pilih karyawan, bulan/tahun, rencana gaji
  Vue->>BFF: POST /api/hr/payroll/slips/calculate-preview
  Note over BFF: require_menu("hr.payroll.slips", "tambah")<br/>resolve_branch(request)
  BFF->>API: POST /hr/payroll/slips/calculate-preview + scope_branch
  API->>DB: Baca employee, individu, attendance, salaryitemscheme
  API->>API: Evaluasi formula lewat AST whitelist (tanpa eval)
  API-->>BFF: {items_income[], items_deduction[], gross_total, deduction_total, net_salary}
  BFF-->>Vue: Tampilkan rincian item (net_salary read-only)

  Maker->>Vue: Sesuaikan item manual (bila diizinkan), klik Simpan & Ajukan
  Vue->>BFF: POST /api/hr/payroll/slips
  Note over BFF: session_json(identity="user_id", branch_field="branch_code")
  BFF->>API: POST /hr/payroll/slips
  API->>DB: TX: hitung ulang total di server (tolak negatif/NaN);<br/>INSERT salaryhistory (status='PENDING', created_by) + salaryitemhistory
  API-->>BFF: 201 {salary_history_id, status: "PENDING"}

  Sup->>BFF: POST /api/hr/payroll/slips/{id}/approve
  Note over BFF: require_menu("hr.payroll.approval", "edit") + branch_scope + actor
  BFF->>API: POST /hr/payroll/slips/{id}/approve
  API->>DB: TX: SELECT ... FROM salaryhistory FOR UPDATE;<br/>Cek actor != created_by; UPDATE status='AUTHORIZED', approved_by=$actor<br/>WHERE status='PENDING' RETURNING;<br/>UPDATE employee SET salaryhistoryid=$1
  API-->>BFF: 200 {status: "AUTHORIZED"}
```

### 3.2 Alur Pengajuan & Otorisasi Reimburse Kesehatan *(jika K1 diaktifkan)*

```mermaid
sequenceDiagram
  actor Maker as Pemohon / HR-KEU
  actor Approver as Supervisor (SPVGA / SPVKEU)
  participant BFF as bff-api
  participant API as api-python
  participant DB as mziss_laz

  Maker->>BFF: POST /api/hr/health-reimbursement/claims {employee_id, reimbursement_date, raw_amount}
  Note over BFF: require_menu("hr.health-reimbursement.claims", "tambah") + resolve_branch
  BFF->>API: POST /hr/health-reimbursement/claims
  API->>DB: TX: Lock healthplafond (FOR UPDATE); hitung 90% di server (FLOOR(raw_amount * 0.9));<br/>Cek saldo >= reimbursable_amount, tidak ada klaim pending & tgl >= last_date;<br/>INSERT reimbursementrealization (isauthorized='F', created_by)
  API-->>BFF: 201 {id, reimbursable_amount, status: "PENDING"}

  Approver->>BFF: POST /api/hr/health-reimbursement/claims/{id}/decide {decision: "APPROVE"|"REJECT", rejection_reason?}
  Note over BFF: require_menu("hr.health-reimbursement.authorization", "edit") + branch_scope + actor
  BFF->>API: POST /hr/health-reimbursement/claims/{id}/decide
  API->>DB: TX: SELECT ... FROM reimbursementrealization FOR UPDATE + FOR UPDATE healthplafond;<br/>Cek actor != created_by;<br/>Klaim atomik WHERE isauthorized='F' RETURNING;<br/>Jika APPROVE: potong healthplafond (cek finalbalance >= 0), set isauthorized='T', approved_by;<br/>Jika REJECT: set isauthorized='R' (soft-reject) + rejection_reason
  API-->>BFF: 200 OK
```

---

## 4. Menu Key & Permission (`isf_auth_zakat`)

Registry di `apps_zakat/web-vue/src/shared/constants/menu-keys.ts`, route di `apps_zakat/web-vue/src/modules/hr/routes.ts`, sidebar grup di `apps_zakat/web-vue/src/modules/hr/menu.ts`, dan seed di `infra/db/migrations/seed/seed-menu-hr-payroll-reimbursement.sql` (**Zakat ONLY**).

> **Koordinasi `sort_order`**: Grup 4–5 menggunakan blok `1101–1112`. Grup 7 menggunakan blok `1201–1211` agar tidak bentrok (verifikasi ulang lintas seed HR sebelum apply).

| `menu_key` | Label | `group_label` | `route_path` | `sort_order` | Aksi `role_menu_permission` | Roles (`isf_auth_zakat`) |
|---|---|---|---|---:|---|---|
| `hr.payroll.parameter-groups` | Grup Parameter Gaji | `Parameter Penggajian` | `/hr/payroll/parameter-groups` | 1201 | `view, tambah, edit, hapus` | `ADM`/`ADMIN` (all); `GA, SPVGA, SPVADM` (`view`) |
| `hr.payroll.parameters` | Komponen Gaji & Tunjangan | `Parameter Penggajian` | `/hr/payroll/parameters` | 1202 | `view, tambah, edit, hapus` | `ADM`/`ADMIN` (all); `GA, SPVGA, SPVADM` (`view`) |
| `hr.payroll.schemes` | Rencana Gaji & Tunjangan | `Parameter Penggajian` | `/hr/payroll/schemes` | 1203 | `view, detail, tambah, edit, hapus` | `ADM`/`ADMIN` (all); `GA, SPVGA, SPVADM` (`view, detail`) |
| `hr.payroll.variables` | Variabel Penggajian | `Parameter Penggajian` | `/hr/payroll/variables` | 1204 | `view, tambah, edit, hapus` | `ADM`/`ADMIN` (all); `GA, SPVGA, SPVADM` (`view`) |
| `hr.payroll.slips` | Slip & Riwayat Penggajian | `Penggajian` | `/hr/payroll/slips` | 1205 | `view, detail, tambah, edit` | `ADM, SPVKEU, SPVGA` (`view, detail, tambah, edit`); `GA` (`view, detail` — atau per **K3**) |
| `hr.payroll.approval` | Otorisasi Penggajian | `Penggajian` | `/hr/payroll/approval` *(atau izin drawer)* | 1206 | `view, detail, edit` | `SPVKEU, SPVGA, ADM` (larangan `maker == approver`) |
| `hr.report.payroll-recap` | Laporan Rekap Gaji Karyawan | `Laporan HR` | `/hr/reports/payroll-recap` | 1207 | `view` | `ADM, GA, SPVGA, SPVKEU` |
| `hr.health-reimbursement.allowances` *(K1)* | Master Tunjangan Kesehatan | `Kesehatan & Reimburse` | `/hr/health/allowances` | 1208 | `view, tambah, edit, hapus` | `ADM, GA, SPVGA` |
| `hr.health-reimbursement.plafonds` *(K1)* | Plafond Kesehatan | `Kesehatan & Reimburse` | `/hr/health/plafonds` | 1209 | `view, tambah, edit` | `ADM, GA, SPVGA, KEU` (+ `STAFF` own-only via K3) |
| `hr.health-reimbursement.claims` *(K1)* | Klaim Reimburse Kesehatan | `Kesehatan & Reimburse` | `/hr/health/claims` | 1210 | `view, detail, tambah, edit` | `ADM, GA, SPVGA, KEU` (+ `STAFF` own-only via K3) |
| `hr.health-reimbursement.authorization` *(K1)* | Otorisasi Reimburse Kesehatan | `Kesehatan & Reimburse` | `/hr/health/authorization` | 1211 | `view, detail, edit` | `SPVGA, SPVKEU, ADM` (larangan `maker == approver`) |

---

## 5. Endpoint Contract

Seluruh endpoint frontend **hanya** memanggil **BFF** (`/api/hr/...`) via `shared/api/client.ts`. Envelope standar: `{"data": ..., "meta": {"request_id": "..."}}` dan JSON **English `snake_case`**.

### 5.1 Parameter & Skema Penggajian (`/api/hr/payroll/...`)

| Method | Path | Auth BFF (`require_menu`) | Scope & Validasi | Ringkasan Request / Response |
|---|---|---|---|---|
| GET | `/api/hr/payroll/parameter-groups` | `hr.payroll.parameter-groups` (`view`) | Global master | Query `search?`, `page=1`, `page_size=25`. Resp: `{rows: [{parameter_group_id, description}], pagination}` |
| POST | `/api/hr/payroll/parameter-groups` | `hr.payroll.parameter-groups` (`tambah`) | Global + `session_json` | Body `{parameter_group_id, description}` (via otorisasi `hr_salary_param_group` jika K2=A, atau direct + audit). |
| PUT | `/api/hr/payroll/parameter-groups/{group_id}` | `hr.payroll.parameter-groups` (`edit`) | `scoped_path` (`quote`) | Body `{description}`. |
| DELETE | `/api/hr/payroll/parameter-groups/{group_id}` | `hr.payroll.parameter-groups` (`hapus`) | `scoped_path` | Tolak 409 bila masih dirujuk di `salaryitemparameter`. |
| GET | `/api/hr/payroll/parameters` | `hr.payroll.parameters` (`view`) | Global master | Filter `search?`, `group_id?`, `is_active?` (`T\|F`), `period?` (`H\|B\|I`), paging. |
| POST | `/api/hr/payroll/parameters` | `hr.payroll.parameters` (`tambah`) | `session_json` + validasi AST formula | Body `{parameter_group_id, parameter_name, direction_type: "M"\|"P"\|"M;P", item_type: "F"\|"P"\|"R", default_value, period: "H"\|"B"\|"I", default_formula?, is_active}`. |
| PUT | `/api/hr/payroll/parameters/{param_id}` | `hr.payroll.parameters` (`edit`) | Validasi AST formula | Update item parameter. |
| PATCH | `/api/hr/payroll/parameters/{param_id}/status` | `hr.payroll.parameters` (`edit`) | `session_json` | Body `{is_active: "T"\|"F"}` (mengganti popup `Aktifkan/NonAktifkan` tanpa auth). |
| DELETE | `/api/hr/payroll/parameters/{param_id}` | `hr.payroll.parameters` (`hapus`) | Global + `session_json` | Hapus item parameter (tolak 409 jika sudah dipakai atau arahkan nonaktif). |
| GET | `/api/hr/payroll/schemes` | `hr.payroll.schemes` (`view`) | Global master | Filter `search?`, `position_id?`, `is_active?`, paging. |
| GET | `/api/hr/payroll/schemes/{scheme_id}` | `hr.payroll.schemes` (`detail`) | Global master | Detail `SalaryScheme` + array `items[]` (`SalaryItemScheme`). |
| POST | `/api/hr/payroll/schemes` | `hr.payroll.schemes` (`tambah`) | `session_json` + validasi AST tiap formula | Body `{scheme_name, position_id, is_active, items[]}`. |
| PUT | `/api/hr/payroll/schemes/{scheme_id}` | `hr.payroll.schemes` (`edit`) | `session_json` + validasi AST | Update master & `items[]` (selaras dengan mekanisme otorisasi K2, tutup celah edit langsung legacy!). |
| PATCH | `/api/hr/payroll/schemes/{scheme_id}/status` | `hr.payroll.schemes` (`edit`) | `session_json` | Body `{is_active: "T"\|"F"}`. |
| DELETE | `/api/hr/payroll/schemes/{scheme_id}` | `hr.payroll.schemes` (`hapus`) | Global + `session_json` | Tolak 409 jika `EXISTS (SELECT 1 FROM personalia.salaryhistory WHERE salaryschemeid=$1)`. |
| GET | `/api/hr/payroll/variables` | `hr.payroll.variables` (`view`) | Global (`tipe_parameter='G'`) | List `ParameterGlobal WHERE tipe_parameter = 'G'`. |
| POST | `/api/hr/payroll/variables` | `hr.payroll.variables` (`tambah`) | `session_json` | Body `{code, value, description?}` — server memaksa `tipe_parameter='G'`. |
| PUT | `/api/hr/payroll/variables/{code}` | `hr.payroll.variables` (`edit`) | `scoped_path` | Update `nilai_parameter`, `deskripsi` (`WHERE tipe_parameter='G'`). |
| DELETE | `/api/hr/payroll/variables/{code}` | `hr.payroll.variables` (`hapus`) | `scoped_path` | Delete `WHERE kode_parameter=$1 AND tipe_parameter='G'`. |

### 5.2 Transaksi Slip & Riwayat Penggajian (`/api/hr/payroll/slips/...`)

| Method | Path | Auth BFF (`require_menu`) | Scope & Validasi | Ringkasan Request / Response |
|---|---|---|---|---|
| GET | `/api/hr/payroll/slips` | `hr.payroll.slips` (`view`) | `resolve_branch`; bila user non-payroll admin (hanya self-service K3), paksa `employee_id = session_employee_id` | Query: `search?`, `month?`, `year?`, `status?` (`PENDING\|AUTHORIZED\|REJECTED`), `branch_code?`, `page=1`, `page_size=25`. Resp: `{rows: [{salary_history_id, employee_id, employee_name, work_unit, position, month_period, year_period, scheme_name, net_salary, status, received_date}], pagination}` — **tanpa** `account_no` di list! |
| GET | `/api/hr/payroll/slips/{salary_history_id}` | `hr.payroll.slips` (`detail`) | `branch_scope` + cek self-service ownership | Detail slip + array `income_items[]`, `deduction_items[]`, `totals`, `print_summary` (rekening di-mask `****1234` atau khusus role berhak). |
| GET | `/api/hr/payroll/slips/lookups/employees` | `hr.payroll.slips` (`tambah`) | `resolve_branch` | Karyawan aktif cabang terkait (`employee_id`, `full_name`, `position_id`, `work_unit_id`, `entry_date`) — **tanpa** `basic_salary` / `account_no` di response lookup! |
| GET | `/api/hr/payroll/slips/lookups/schemes` | `hr.payroll.slips` (`tambah`) | Global master aktif | Skema aktif (`WHERE positionid = $1 AND isactive = 'T'`). |
| POST | `/api/hr/payroll/slips/calculate-preview` | `hr.payroll.slips` (`tambah`) | `resolve_branch` (validasi `employee_id` milik cabang) | Body `{employee_id, salary_scheme_id, month_period, year_period}`. Server hitung rumus via AST parser (`GP`, `HE`, `HTE`, `OTT`, `UML`, `mk`, `Rk`, `SPK`, `KS`, `JBT`) dan kembalikan breakdown Pendapatan & Potongan. |
| POST | `/api/hr/payroll/slips` | `hr.payroll.slips` (`tambah`) | `resolve_branch` + `session_json` | Body `{employee_id, salary_scheme_id, month_period, year_period, description?, items: [{salary_item_scheme_id, item_value, is_active}]}`. Server validasi non-negatif/NaN, hitung `net_salary` dari baris aktif (`M` minus `P`, `'M;P'` masuk keduanya), cek duplikat periode (409), simpan `status='PENDING'` (jika K2 aktif). |
| PUT | `/api/hr/payroll/slips/{salary_history_id}` | `hr.payroll.slips` (`edit`) | `branch_scope` + `session_json` | Tolak 409 jika sudah `AUTHORIZED` (wajib lewat mekanisme revisi/reversal bila terkunci). Recompute `net_salary` di server. |
| POST | `/api/hr/payroll/slips/{salary_history_id}/approve` | `hr.payroll.approval` (`edit`) | `branch_scope` + `session_json` + **larangan `maker == approver`** | TX `FOR UPDATE`: klaim atomik `WHERE status='PENDING'`, set `AUTHORIZED`, update `employee.salaryhistoryid`. |
| POST | `/api/hr/payroll/slips/{salary_history_id}/reject` | `hr.payroll.approval` (`edit`) | `branch_scope` + `session_json` + **larangan `maker == approver`** | Body `{rejection_reason}`. Set `status='REJECTED'`. |

### 5.3 Laporan Rekap Gaji Karyawan (`/api/hr/report/payroll-recap`)

| Method | Path | Auth BFF (`require_menu`) | Scope & Validasi | Ringkasan Request / Response |
|---|---|---|---|---|
| GET | `/api/hr/report/payroll-recap` | `hr.report.payroll-recap` (`view`) | `resolve_branch`; **no fetch on mount** di UI | Query: `month` (wajib, 1..12), `year` (wajib, 4 digit), `branch_code?`, `work_unit?`, `status?` (`AUTHORIZED` default), `page=1`, `page_size=25`. Resp: `{rows: [{salary_history_id, employee_id, employee_name, position_name, work_unit_name, branch_code, basic_salary, attendance_allowance, dplk_allowance, phone_allowance, overtime_pay, meal_allowance, jamsostek_allowance, other_income, gross_salary, dplk_deduction, jamsostek_deduction, qardhul_hasan_deduction, tax_deduction, other_deduction, total_deduction, net_salary}], summary, pagination}`. |
| GET | `/api/hr/report/payroll-recap/export.xlsx` | `hr.report.payroll-recap` (`view`) | `resolve_branch` + `stream_report_export` | Query sama (tanpa pagination). Stream `.xlsx` dari `report-api` memakai `safe_cell()` di semua sel teks. |

### 5.4 Kesehatan & Reimburse (`/api/hr/health-reimbursement/...` — *Aktif bila K1 disetujui*)

| Method | Path | Auth BFF (`require_menu`) | Scope & Validasi | Ringkasan Request / Response |
|---|---|---|---|---|
| GET / POST / PUT / DELETE | `/api/hr/health-reimbursement/allowances` | `hr.health-reimbursement.allowances` (`view/tambah/edit/hapus`) | Global master | CRUD `healthreimbursement` PK `(rank, reimbursement_type ['RJ'\|'RI'], marital_status ['TK'\|'K0'\|'KN'])`. |
| GET | `/api/hr/health-reimbursement/plafonds` | `hr.health-reimbursement.plafonds` (`view`) | `resolve_branch` (+ self-only bila `STAFF`) | Daftar `healthplafond` join `employee` & `individu` (tanpa PII KTP; rekening opsional/ter-mask). |
| POST | `/api/hr/health-reimbursement/plafonds` | `hr.health-reimbursement.plafonds` (`tambah`) | `resolve_branch` + `session_json` | Tambah plafond manual untuk 1 karyawan; server lookup tarif `healthreimbursement` & hitung `final_balance = total_plafond - realization`. |
| POST | `/api/hr/health-reimbursement/plafonds/sync-missing` | `hr.health-reimbursement.plafonds` (`tambah`) | `resolve_branch` + `session_json` | Sync karyawan aktif masa kerja > ~6 bulan yang belum punya baris `healthplafond` di cabang tersebut. |
| POST | `/api/hr/health-reimbursement/plafonds/year-rollover` | `hr.health-reimbursement.plafonds` (`edit`) | `resolve_branch` + `session_json` + guard tahun | Reset tahun baru (`target_year`); tolak 409 jika sudah pernah rollover tahun `>= target_year`. |
| GET | `/api/hr/health-reimbursement/claims` | `require_any_menu(["hr.health-reimbursement.claims","hr.health-reimbursement.authorization"])` (`view`) | `resolve_branch` (+ self-only bila `STAFF`) | Query `status?` (`PENDING\|AUTHORIZED\|REJECTED`), `date_from?`, `date_to?`, `employee_id?`, paging. |
| POST | `/api/hr/health-reimbursement/claims` | `hr.health-reimbursement.claims` (`tambah`) | `resolve_branch` + `session_json` | Body `{employee_id, reimbursement_date, raw_amount, notes?}`. **Server** hitung `reimbursable_amount = floor(raw_amount * 0.9)`, lock `healthplafond FOR UPDATE`, cek saldo & klaim pending/tanggal. |
| PUT | `/api/hr/health-reimbursement/claims/{claim_id}` | `hr.health-reimbursement.claims` (`edit`) | `branch_scope` + `session_json` | Hanya boleh ubah saat status `'F'` (pending); recompute 90% & saldo di server. |
| POST | `/api/hr/health-reimbursement/claims/{claim_id}/decide` | `hr.health-reimbursement.authorization` (`edit`) | `branch_scope` + `session_json` + **larangan `maker == approver`** | Body `{decision: "APPROVE"\|"REJECT", rejection_reason?}`. TX `FOR UPDATE` pada claim + `healthplafond`. Soft-reject `'R'` (bukan delete). |
| GET | `/api/hr/health-reimbursement/reports/export.xlsx` | `hr.health-reimbursement.plafonds` (`view`) | `resolve_branch` + `stream_report_export` | Export `.xlsx` realisasi & plafond kesehatan (pakai `safe_cell()`). |

---

## 6. Database & DWH View

### 6.1 Tabel Eksisting & Migrasi Pengaman (`mziss_laz`, schema `personalia` — Zakat Only)

Memanfaatkan 9 tabel eksisting di `personalia.*` + migrasi aditif yang aman terhadap data legacy:

| Tabel Eksisting | Sequence Resmi | Penambahan Guard / Kolom Baru (Zakat Only) |
|---|---|---|
| `personalia.salaryitemparametergroup` | PK varchar | *(Opsional)* `created_by`, `updated_at` |
| `personalia.salaryitemparameter` | `seq_salaryitemparameter` | Pastikan `nextval` (`last_value=32`); cek FK logis `parametergroupid` |
| `personalia.salaryscheme` | `seq_salaryscheme` | `created_by`, `updated_at` |
| `personalia.salaryitemscheme` | `seq_salaryitemscheme` | `INDEX idx_sis_scheme ON (salaryschemeid)` |
| `personalia.salaryhistory` | `seq_salaryhistory` | **Unique index** `uq_salaryhistory_emp_period (employeeid, monthperiod, yearperiod)` *(0 duplikat di dev)*; kolom `auth_status VARCHAR(15) DEFAULT 'AUTHORIZED'` (data historis terisi `'AUTHORIZED'`, slip baru `'PENDING'`), `created_by VARCHAR(50)`, `approved_by VARCHAR(50)`, `approved_at TIMESTAMPTZ`, `rejection_reason VARCHAR(300)` |
| `personalia.salaryitemhistory` | `seq_salaryitemhistory` | Index `(salaryhistoryid)`. **Catatan dev**: query wajib `INNER JOIN salaryhistory` agar 12 baris orphan legacy tidak ikut terhitung |
| `personalia.healthreimbursement` | PK `(rank, reimbursementtype, maritalstatus)` | *(Kondisional K1)* check `reimbursementvalue >= 0` |
| `personalia.healthplafond` | PK `employeeid` | *(Kondisional K1)* check `finalbalance >= 0`; tandai/arsipkan 3 baris orphan 2013 |
| `personalia.reimbursementrealization` | `seq_reimbursementrealization` | *(Kondisional K1)* kolom `raw_nominal DOUBLE PRECISION`, `created_by VARCHAR(50)`, `approved_by VARCHAR(50)`, `approved_at TIMESTAMPTZ`, `rejection_reason VARCHAR(300)` (support soft-reject `'R'`); tandai 1 baris orphan 2013 |

> **Aturan SQL wajib**: seluruh query memakai parameter asyncpg `$1..$n`, tipe konversi memakai **`CAST(x AS type)`** (dilarang `::`), dan ID baru memakai **`nextval('personalia.seq_*')`** (bukan `personalia.id_gen` yang tertinggal).

### 6.2 DWH View: `dwh.v_hr_payroll_recap`

File: `infra/db/migrations/dwh/v_hr_payroll_recap.sql` (**Zakat ONLY**, gunakan `CAST()`, tanpa `::`):
- Sumber: `personalia.salaryhistory sh` JOIN `personalia.employee e ON e.employeeid = sh.employeeid` JOIN `personalia.individu i ON i.individuid = e.individuid` LEFT JOIN `personalia.salaryscheme ss ON ss.salaryschemeid = sh.salaryschemeid` LEFT JOIN `personalia.workunit wu ON wu.workunitid = e.workunitid` LEFT JOIN `personalia.position p ON p.positionid = e.positionid` LEFT JOIN `transaction.branchlocation bl ON bl.branch_code = i.branchcode` LEFT JOIN agregasi `personalia.salaryitemhistory sih` + `personalia.salaryitemscheme sis` (berdasarkan `sh.salaryhistoryid`).
- Memproyeksikan kolom periode (`month_period`, `year_period`), metadata unit/jabatan/cabang (`branch_code`, `branch_name`), status otorisasi (`auth_status`), serta komponen pendapatan & potongan yang teragregasi bersih (`gross_salary`, `total_deduction`, `net_salary`) **tanpa** menyertakan PII sensitif (`identitynumber`, `accountno` di view rekap umum).
- Memperbaiki seluruh bug kalkulasi legacy `fRekapGajiNew_data.py` (`Zakat` tidak menimpa `Potongan QH`, `Potongan QH` tidak dimasukkan ke `gross_salary`, `basic_salary` selalu masuk ke `gross_salary`).

---

## 7. Keamanan (Checklist A1–F11)

Mengacu pada `.agents/skills/nuwis-skill-security-review/SKILL.md`:

| Checklist | Risiko / Skenario di Legacy | Kontrol Wajib di `isf-app` |
|---|---|---|
| **A1, A2, A6** | Popup menu `pMnuGrupParameter`, `pMnuItemParameter`, `pMnuRencanaGaji`, `pMnuGajiPokok`, `pMnuHG`, `pMnuQTunjKesehatan` tanpa `AllowedGroups`; `pMnuReimburse`/`MnuOtorReimburse` memakai role usang `ADMPER`/`HRD`. | Setiap endpoint di `bff-api/app/modules/hr/{payroll,health_reimbursement}.py` wajib memakai `Depends(require_menu(menu_key, action))` (`GET`→`view`/`detail`, `POST`→`tambah`, `PUT`/`PATCH`→`edit`, `DELETE`→`hapus`). Route `calculate-preview` menggunakan `action="tambah"`. |
| **A3, A4, A11, B3** | Query gaji, rekap gaji, plafond, & klaim kesehatan tidak memfilter `individu.branchcode` → user cabang A bisa melihat/mengubah slip & saldo cabang B. | Endpoint list, lookup pegawai, detail by-id (`/{salary_history_id}`, `/{claim_id}`, `/{employee_id}`), approval, laporan, dan export wajib memakai `resolve_branch(request, requested)` / `branch_scope(request)` di BFF dan `add_branch_filter(..., "i.branchcode", scope_branch)` di `api-python` / `report-api` (404 lintas cabang). |
| **A5, B5** | Identitas maker/approver tidak konsisten atau kosong. | BFF memakai `session_json(request, identity=..., branch_field=...)` / `session_user_id(request)`. `api-python` memakai `require_actor(...)`, tidak pernah fallback ke `'SYSTEM'`. |
| **A7, A9, A12** | Proxy & path traversal parameter string (`group_id`, `code`, `employee_id`). | Seluruh panggilan internal via `internal_client()` (`get_api_python`, `post_api_python`, `stream_report_export`); path param string di-`quote(val, safe="")` (`scoped_path`). |
| **B1, B2** | SQL/OQL injection pada search `fPeragaanSalaryHistory`, `Penggajian.py`, `ParameterHitunganGaji.py`, `Reimburse.py`, `PlafondKesehatan.py`. | 100% parameterized asyncpg `$1..$n`, `CAST(x AS type)`, dan `ORDER BY` via whitelist dict. |
| **B4, F2, F7** | `str(sys.exc_info()[1])` dikirim mentah ke client atau exception ditelan saat rollback. | Seluruh error response memakai `safe_error(e)` dan log hanya mencatat `type(exc).__name__`. |
| **B6, B7, B12, B13, B15** | (1) `fAddSalaryHistory` & `fEditSalaryHistory2` tanpa maker-checker; (2) `fEditSalaryScheme` & `Aktif/NonAktif` bypass `HR005–HR011`; (3) `SalaryValue` & 90% reimburse dihitung di client; (4) `fOtorReimburse` tanpa `FOR UPDATE` & tanpa larangan `maker == approver`; (5) reject reimburse melakukan hard-delete. | • **Maker-checker wajib**: semua approve/reject slip gaji, parameter (sesuai K2), dan klaim reimburse wajib cek **`_norm_user(created_by) != _norm_user(actor)`** (tolak `403`).<br>• **Transisi atomik & `FOR UPDATE`**: approve slip (`WHERE auth_status='PENDING' RETURNING`), approve klaim (`SELECT ... FOR UPDATE` pada `reimbursementrealization` **dan** `healthplafond` agar bebas double-deduction/race condition).<br>• **Server-side recomputation**: total slip gaji (`gross - deduction`), faktor `0.9` reimburse kesehatan, dan sisa saldo selalu dihitung server — menolak nilai negatif/`NaN`/`Inf` (422).<br>• Soft-reject `'REJECTED'`/`'R'` + `rejection_reason` (bukan hard-delete). |
| **B10** | **RCE `eval()`** di `ParameterHitunganGaji.py:216` pada string `salaryitemscheme.formula`. | Hapus `eval()` total. Bangun evaluator ekspresi **AST Python whitelist** (`ast.parse(..., mode='eval')`) yang hanya mengizinkan `BinOp` (`+`, `-`, `*`, `/`), `UnaryOp`, `Compare` (`=`, `<`, `>`), konstanta numerik/string, dan variabel whitelist (`GP`, `HE`, `HTE`, `mk`, `bk`, `tk`, `OT1..5`, `OTT`, `UML`, `Rk`, `SPK`, `KS`, `JBT`), plus pre-normalisasi aman sufiks `Rb` → `*1000`. Validasi ulang formula saat `POST`/`PUT` parameter & skema. |
| **B16, D1** | Formula injection pada export Excel (`RekapGaji`, `PlafondKesehatan`, `ReimburseRealization`, `tmpltgaji`) & RTF injection (`CetakSlipGaji`). | Seluruh export `.xlsx` di `report-api` wajib melewati `app.shared.xlsx.safe_cell()`. Cetak slip gaji di `web-vue` memakai komponen Print HTML ter-escape (`{{ }}`, **tanpa `v-html`**) atau export `.xlsx` memakai `safe_cell()`. |
| **F1, F3, F4, F6, F8, F9, F11** | **Kebocoran PII & nominal gaji**: `fPeragaanSalaryHistory_intr.py` men-comment-out filter role sehingga semua user melihat gaji seluruh karyawan; `AccountNo` & `BasicSalary` ikut diekspos di lookup/rekap. | • **Kontrol akses nominal gaji**: `basic_salary` dan `salary_value` **tidak boleh** muncul di lookup umum (`lookups/employees`) atau endpoint non-payroll (`employees` list). Jika self-service `STAFF` diaktifkan (K3), `STAFF` hanya dapat membaca slip/plafond miliknya sendiri (`employee_id == session_employee_id`, 404/403 bila ID lain).<br>• **Audit log & logging bersih**: `AuditWriter.log(...)` di BFF dan `logger.*` **hanya** mencatat metadata (`menu_key`, `action`, `salary_history_id`, `claim_id`, `month_period`, `year_period`, `decision`) — **dilarang keras** mencatat `basic_salary`, `salary_value`, `nominal`, `account_no`, atau rincian komponen gaji.<br>• `account_no` hanya tampil bila diperlukan untuk cetak/transfer slip dan di-mask di tabel daftar (`****XXXX`). |
| **E1, E3, F10** | Secret/DSN/PII di script test atau dokumen. | `testing/api-e2e/e2e-hr-payroll.sh` & dokumen tidak mencetak DSN/password (`infra/.env`) maupun nominal gaji/PII nyata. |

---

## 8. Keputusan Terbuka (Menunggu Konfirmasi User sebelum Fase B)

1. **K1 — Nasib Fitur Kesehatan & Reimburse (*Orphaned* di `menus/personalia.mnu`)**:
   - *Konteks*: Menu Plafond Kesehatan & Reimburse Kesehatan telah dihapus dari `menus/personalia.mnu` aktif (hanya ada di `Backup/personalia.mnu`), variabel `reimburse`/`PLAFOND` di `ParameterHitunganGaji.py` dan `CetakSlip.py` telah di-comment-out, `fEditPlafondKesehatan` hilang, dan seluruh data dev (`healthplafond` 3 baris, `reimbursementrealization` 1 baris) adalah data orphan tahun 2013.
   - *Opsi A (**Rekomendasi**)*: **Tunda / Nonaktifkan implementasi UI & API Kesehatan/Reimburse pada fase ini (fokus Penggajian aktif)** sambil menanyakan apakah bisnis Zakat masih memakai reimburse internal atau sudah pindah ke asuransi/BPJS eksternal; jika masih dipakai, modul `/api/hr/health-reimbursement/...` diaktifkan sesuai spesifikasi §5.4.
   - *Opsi B*: Migrasikan penuh Penggajian + Kesehatan/Reimburse sekaligus dalam Fase B.

2. **K2 — Mekanisme Maker-Checker untuk Parameter Gaji (`HR005–HR011`) & Slip Gaji (`SalaryHistory`)**:
   - *Konteks*: Legacy menggunakan `otorisasi` (`HR005–HR011`, `SPVGA`) pada tambah/ubah/hapus grup & item parameter dan tambah skema, tetapi melompatinya pada `EditScheme`, `Aktif/NonAktif`, `ParameterGlobal`, dan seluruh pembuatan/edit Slip Gaji.
   - *Opsi A (**Rekomendasi**)*: Terapkan maker-checker **internal pada Slip Gaji** (`PENDING` → `AUTHORIZED`/`REJECTED` oleh `SPVKEU`/`SPVGA` dengan `maker != approver` + kunci edit slip yang sudah `AUTHORIZED`), dan gunakan maker-checker untuk perubahan Parameter/Skema Gaji (baik via tabel `otorisasi.submission` terpusat atau status `PENDING`/`AUTHORIZED` di `hr`).
   - *Opsi B*: Pertahankan CRUD langsung untuk Slip Gaji (parity mentah legacy) dan hanya pakaikan `otorisasi` pada `HR005–HR011`. *(Tidak direkomendasikan dari sisi audit/keamanan keuangan.)*

3. **K3 — Akses Self-Service `STAFF` & Penyelarasan Role `SPVKEU` / `GA` / `SPVGA`**:
   - *Konteks*: `personalia.mnu` aktif membatasi Penggajian hanya ke `ADM;SPVKEU;SPVGA`, sedangkan Laporan Rekap ke `ADM;GA;SPVGA`, dan `pMnuRiwayatGaji.mnu` ke `GA;SPVGA`. Sementara `Backup/personalia.mnu` memberi akses baca slip pribadi & riwayat reimburse kepada `MGR;GM;DIR;STAFF`.
   - *Opsi A (**Rekomendasi**)*: Fase awal batasi manajemen Penggajian penuh untuk `ADM`/`ADMIN`, `SPVKEU`, `SPVGA` (+ `GA` sesuai matriks menu §4), lalu tambahkan akses self-service `STAFF` **hanya baca slip & plafond milik sendiri** (`employee_id == session_employee_id`) setelah mapping `isf_auth.users ↔ employeeid` (Grup 4 O2) siap.
   - *Opsi B*: Hanya admin/supervisor (`ADM, GA, SPVGA, SPVKEU`) tanpa self-service karyawan.

4. **K4 — Integrasi Jurnal Akuntansi (`core/` / `transaction.*`) untuk Penggajian & Reimburse**:
   - *Konteks*: Legacy tidak mem-posting jurnal GL dari modul Penggajian maupun Kesehatan; biaya gaji (`530101`) dicatat terpisah di Keuangan.
   - *Opsi A (**Rekomendasi**)*: Pertahankan batas modul legacy pada Fase 1 (**tidak** auto-posting GL dari HR agar parity & risiko buku besar terkendali), dan jadwalkan integrasi pengajuan pengeluaran gaji ke `finance.transactions.amil_expense` sebagai peningkatan terpisah bila dibutuhkan.
   - *Opsi B*: Tambahkan auto-posting jurnal akuntansi saat approve slip gaji / reimburse langsung di Fase B.

5. **K5 — Normalisasi Rumus Komponen Gaji (`Rb` vs `Rp`, `Cuti`, `reimburse`, & `ParameterGlobal` `'G'`)**:
   - *Konteks*: Formula legacy memakai sufiks `Rb` (ribuan, mis. `40Rb`, `250Rb`) sementara tooltip UI menulis `Rp`; `ParameterGlobal[tipe_parameter='G']` berisi 8 variabel termasuk 1 record tampak seperti data uji (`009050775`); serta variabel `Cuti` & `reimburse` di-comment-out di `ParameterHitunganGaji.py`.
   - *Opsi A (**Rekomendasi**)*: Pertahankan kompatibilitas evaluator AST terhadap data eksisting (`Rb` → `*1000`, `GP`, `HE`, `HTE`, `OTT`, `UML`, `mk`, `Rk`, `SPK`, `KS`, `JBT`) dan perbaiki tooltip UI agar akurat (`Rb`), serta biarkan `Cuti`/`reimburse` tetap nonaktif sampai diputuskan eksplisit.
   - *Opsi B*: Migrasi seluruh string rumus menjadi nilai numerik eksplisit dan hapus dukungan `Rb`.

6. **K6 — Penanganan Anomali Data Dev (`12` orphan `salaryitemhistory` & data health 2013)**:
   - *Opsi A (**Rekomendasi**)*: Query `salaryitemhistory` wajib `INNER JOIN salaryhistory`, sedangkan data orphan di dev dibiarkan read-only (atau dibersihkan lewat script maintenance terpisah setelah verifikasi produksi).
   - *Opsi B*: Hapus langsung baris orphan di `mziss_laz_dev` saat migrasi Layer 1.
