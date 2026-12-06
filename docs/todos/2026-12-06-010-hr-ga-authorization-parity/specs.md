# Specs: Grup 9 — Otorisasi HR/GA, Fondasi Domain `hr` & Role Parity

**Portal:** `zakat` (`mziss_laz`, `isf_auth_zakat`)  
**Domain:** `hr` (baru) & `generalaffair` (eksisting), terintegrasi dengan `finance.monitoring.authorization`  
**Tipe:** Fondasi Domain + Integrasi Maker-Checker (`otorisasi`) + Role/Menu Seed Parity  
**Legacy Ref:** `docs/legacy-apps/personalia/menus/personalia.mnu`, `personalia.py`, `HR001`–`HR011` (`enterprise.otorparameter`)  
**Rujukan Arsitektur:** [ADR-0001](../../adr/0001-otorisasi-wakaf-port-generik.md), [ADR-0002](../../adr/0002-otorisasi-fund-master-data.md), [Pola Otorisasi Grup 011](../2026-12-04-011-fund-otorisasi-parity/README.md)  
**Tanggal:** 2026-12-06

---

## 1. Konteks & Tujuan

Seluruh fitur HR & GA hasil analisis Grup 1–6 (dan Grup 8 yang akan datang) membutuhkan dua fondasi bersama sebelum implementasi Fase B dimulai:
1. **Integrasi Otorisasi HR & GA mengikuti ADR-0002**: mendaftarkan entitas HR/GA ke `otorisasi` dengan **gate approver per-entity** (`_ENTITY_APPROVER_MENU`), `_HOLD_GUARD_PROVIDERS` berkanonisasi ID, tanpa mempercayai snapshot `before` dari client, serta **mencabut hak `SPVGA` berlebih** di `finance.monitoring.authorization` (`edit`/`tambah`/`hapus`/`detail`) agar `SPVGA` tidak bisa menyetujui transaksi keuangan dan `SPVACC`/`SPVKEU` tidak bisa menyetujui/melihat data PII HR/GA.
2. **Fondasi Domain Baru `hr` & Role Parity**: mendefinisikan `DomainId = 'hr'` di `web-vue` (rail domain, `menu-keys.ts`, `RoleMenuView.vue`, modul `modules/hr/`), struktur modul `api-python`, `bff-api`, dan `report-api`, serta menambahkan 4 role legacy yang belum ada (`MGR`, `GM`, `DIR`, `STAFF`) di `enterprise.peran` dan `isf_auth`.

---

## 2. Integrasi Otorisasi HR & GA (Mengikuti ADR-0002)

### 2.1 Katalog `entity_type` (FROZEN setelah rilis)

Mengikuti pola snake_case English ADR-0002, berikut pemetaan kode legacy `HR001`–`HR011` + entitas GA (dari Grup 1 & 3 apabila opsi maker-checker disetujui):

| `entity_type` | `module` (`otorisasi`) | Legacy Ref | Approver Menu (`_ENTITY_APPROVER_MENU`) | Maker Menu (`_ENTITY_MENU`) | Status Aktif di Fase Fondasi |
|---|---|---|---|---|---|
| `hr_employee` | `hr` | `HR001`, `HR002` | `hr.approval.employee` (`SPVGA`) | `hr.employees` (`create`/`update`) | **Wajib** (Grup 5, Opsi D1) |
| `hr_salary_param_group` | `hr` | `HR005`–`HR007` | `hr.approval.payroll_param` (`SPVGA`) | `hr.payroll.parameter-groups` | Disiapkan untuk Grup 7 (`create`/`update`/`delete`) |
| `hr_salary_param` | `hr` | `HR008`–`HR010` | `hr.approval.payroll_param` (`SPVGA`) | `hr.payroll.parameters` | Disiapkan untuk Grup 7 |
| `hr_salary_scheme` | `hr` | `HR011` (+ edit/delete parity) | `hr.approval.payroll_param` (`SPVGA`) | `hr.payroll.schemes` | Disiapkan untuk Grup 7 |
| `ga_asset_depreciation` | `generalaffair` | `fDepreciation` | `generalaffair.approval.asset` (`SPVGA`) | `generalaffair.asset.depreciation` | Kondisional — ikut Keputusan O1 Grup 1 |
| `ga_asset_disposal` / `ga_asset_value` | `generalaffair` | `fEditFixedAsset` | `generalaffair.approval.asset` (`SPVGA`) | `generalaffair.asset.list` | Kondisional — ikut Keputusan O2 Grup 1 |
| `ga_atk_stock_opname` | `generalaffair` | `fStockOpname` (`HR003`/`HR004` tetap direct) | `generalaffair.approval.atk` (`SPVGA`) | `generalaffair.atk.opname` | Kondisional — hanya jika Opsi B Grup 3 dipilih (default Grup 3 = direct) |

> **Catatan Fail-Closed (ADR-0001 D1 / ADR-0002):** Seed `otorisasi.entity_config` untuk setiap `entity_type` **hanya boleh di-apply setelah** dispatcher dan `_HOLD_GUARD_PROVIDERS` entitas tersebut terpasang di kode `api-python`. Untuk entitas yang baru disiapkan (mis. Grup 8), jangan masukkan baris `otorisasi.entity_config` dulu sampai modul Grup 8 selesai dibangun.

### 2.2 Arsitektur Gate Approver Per-Entity (`_ENTITY_APPROVER_MENU`)

```mermaid
flowchart LR
  User["Browser (web-vue)"] -->|"session cookie + CSRF"| BFF["bff-api :7000\nmonitoring.py"]
  BFF -->|"require_menu / _require_decider"| Gate{"Role Gate\n_ENTITY_APPROVER_MENU"}
  Gate -->|"SPVACC / SPVKEU\n(finance:edit)"| DenyHR["deny_entity_type =\n[donor_*, zisam_*, collection_target,\nhr_*, ga_*]"]
  Gate -->|"SPVGA\n(finance:view saja +\nhr.approval.* / ga.approval.*)"| AllowHR["allow_entity_type =\n[hr_*, ga_* sesuai izin]"]
  DenyHR --> API["api-python :8000\nauthorization/service.py"]
  AllowHR --> API
  API -->|"FOR UPDATE + _assert_may_decide"| DB[("mziss_laz\notorisasi.submission")]
```

1. **BFF (`apps_zakat/bff-api/app/modules/finance/monitoring.py`)**:
   - Tambahkan konstanta menu izin approver (tanpa halaman/route sendiri):
     - `_APPROVER_MENU_HR_EMPLOYEE = 'hr.approval.employee'`
     - `_APPROVER_MENU_HR_PAYROLL = 'hr.approval.payroll_param'` (untuk Grup 8)
     - `_APPROVER_MENU_GA_ASSET = 'generalaffair.approval.asset'` (jika Grup 1 O1/O2 memakai `otorisasi`)
   - Daftarkan di `_ENTITY_APPROVER_MENU` dan `_ENTITY_MENU` (hanya untuk entity yang dispatcher-nya sudah siap; entity belum terdaftar di `_ENTITY_MENU` otomatis ditolak 403 di `_check_dynamic_menu`).
   - Fungsi yang sudah ada (`_decision_scope`, `_require_decider`, `_hidden_entity_types`, `_visibility`, `get_submission`) otomatis bekerja simetris:
     - **Pemegang `finance.monitoring.authorization:edit` (`SPVACC`, `SPVKEU`, `SPVDIST`)**: mendapat `deny_entity_type` berisi semua `hr_*` dan `ga_*` (plus `donor_*`, `zisam_*`, `collection_target`), dan **disembunyikan** di `list_pending` serta ditolak 403 di `get_submission` (lindungi PII pegawai: NIK/KTP, gaji pokok, rekening bank, keluarga).
     - **Pemegang `hr.approval.*:edit` (`SPVGA`)** setelah hak `finance.monitoring.authorization:edit` dicabut: hanya punya `finance.monitoring.authorization:view`, sehingga `_decision_scope()` mengirim `allow_entity_type = [entity HR/GA miliknya]` (fail-closed — semua entity keuangan & fund ditolak 403) dan `_visibility()` mengirim `include_entity_type = [entity HR/GA miliknya]`.
   - **Perbaikan `my-submissions` untuk Maker (`ADM` & `GA`)**:
     - Saat ini `GET /api/finance/monitoring/authorization/my-submissions/` tanpa query `entity_type` mensyaratkan `finance.monitoring.authorization:view`. `ADM` sudah punya, tetapi `GA` belum (di legacy `GA` punya `List Data Belum Otorisasi`).
     - Opsi desain (lihat Keputusan Terbuka O3): izinkan `my_submissions` untuk pemegang salah satu menu di `_ENTITY_MENU` dengan memfilter hasil agar hanya menampilkan `entity_type` yang user punya `view` di `_ENTITY_MENU`, ATAU sediakan tab/filter per `entity_type` di halaman modul HR/GA (`?entity_type=hr_employee`).

2. **api-python (`apps_zakat/api-python/app/modules/finance/monitoring/authorization/service.py`)**:
   - Penegakan `_assert_may_decide(sub, deny_entity_types, allow_entity_types)` tetap berjalan di dalam transaksi `SELECT ... FOR UPDATE` (`start_approve`, `reject`, `bulk_approve`, `bulk_reject`).
   - **Larangan Bypass Limit**: seluruh entity HR/GA wajib masuk `_HOLD_GUARD_PROVIDERS` (yang otomatis mengisi `HOLD_GUARDED_ENTITIES`) dan **tidak** masuk `ENTITY_TRANSACTION_CODE`, sehingga `nilai_limit = 0` dan `entity_type not in HOLD_GUARDED_ENTITIES == False` → selalu `PENDING` (tidak pernah auto-`AUTHORIZED`).
   - **Kanonisasi ID di `_HOLD_GUARD_PROVIDERS`**:
     - Guard untuk entity update/delete wajib menormalisasi ID target sebelum query dan menuliskannya kembali ke `payload`:
       - Untuk ID string seperti `employee_id` (`VARCHAR`): `payload['employee_id'] = raw_id.strip().upper()` (atau pola kanonik yang konsisten dengan PK di `personalia.employee`) agar `"emp01"` / `" EMP01 "` tidak lolos check duplikat `s.payload->>'employee_id' = $3` (409 Hold).
       - Untuk ID integer (mis. `salary_scheme_id`, `asset_id`): `int(raw_id)` (`> 0`) agar `"05"` / `5.0` tidak lolos hold (pola `donors/authorization.py:163-164`).
     - Guard mengunci baris target (`SELECT ... FOR UPDATE`, filter `branchcode` submission untuk entitas ber-cabang seperti `individu`/`employee`/`fixedasset`), melakukan pre-validasi payload (422 sinkron), dan menolak `409` jika ada submission `PENDING`/`PROCESSING` untuk objek yang sama (`exclude_submission_id` dipakai saat revisi `REJECTED`).
   - **Tanpa Snapshot `before` dari Client**:
     - BFF membuang kunci reserved (`before`, `action` dari jalur create/update jika dibentuk server) sebelum mengirim ke api-python (atau dispatcher mengabaikan `before`).
     - Komponen renderer di drawer (`PAYLOAD_RENDERERS`) memuat kondisi data **saat ini** langsung dari endpoint detail server (mis. `GET /api/hr/employees/{id}`) untuk menampilkan diff sebelum–sesudah kepada `SPVGA`.

3. **web-vue (`apps_zakat/web-vue`)**:
   - `src/types/authorization.ts`: daftarkan semua entity HR/GA ke `ENTITY_APPROVER_MENU` (cermin BFF `_ENTITY_APPROVER_MENU`) agar `canDecideEntity()` menonaktifkan checkbox & tombol Otorisasi/Tolak bagi user non-approver.
   - `src/modules/finance/components/authorization/payload/index.ts`: tempat registrasi renderer payload khusus (`HrEmployeePayload.vue`, dll.) di `PAYLOAD_RENDERERS`.
   - `src/modules/finance/views/monitoring/AuthorizationView.vue`: tambahkan opsi filter `entityTypes` dan `summaryFor()` yang **hanya** menampilkan label ringkas aman (mis. Aksi `CREATE/UPDATE`, Nama/NIK, Cabang — **dilarang** menampilkan NIK KTP, no. rekening, gaji pokok, atau no. HP di tabel daftar).

### 2.3 Pencabutan Hak Berlebih `SPVGA` & Penyelarasan Menu Monitoring

Mengikuti pola `infra/db/migrations/seed/seed-menu-fund-otorisasi.sql`:
- **Cabut** `edit`, `tambah`, `hapus`, `detail` dari `SPVGA` pada `finance.monitoring.authorization`; pertahankan **hanya `view`** agar `SPVGA` tetap bisa membuka halaman `/finance/monitoring/authorization`.
- **Berikan** ke `SPVGA`:
  - `hr.approval.employee` (`view`, `edit`, `detail`)
  - `hr.approval.payroll_param` (`view`, `edit`, `detail`) — disiapkan saat Grup 8 atau di seed fondasi bila menu izin sudah didefinisikan
  - `finance.monitoring.history` (`view`, `detail`) — parity `Auditrail › Histori Otorisasi Data` (`AllowedGroups='ADM;SPVGA'`).

---

## 3. Fondasi Domain Baru `hr`

### 3.1 Struktur Frontend (`apps_zakat/web-vue/src/`)

1. **`shared/constants/domains.ts`**:
   - Perluas `DomainId`:
     ```ts
     export type DomainId = 'finance' | 'generalaffair' | 'hr' | 'fundraising' | 'distribution' | 'appadmin'
     ```
   - Daftarkan `hrMenu` di `DOMAIN_MAP` dan masukkan `'hr'` ke `DOMAIN_ORDER`:
     `['finance', 'distribution', 'fundraising', 'hr', 'generalaffair', 'appadmin']`.
   - Ikon Lucide di `modules/hr/menu.ts`: gunakan ikon distingtif yang belum dipakai rail (`UsersRound` atau `BriefcaseBusiness` atau `IdCard` dari `lucide-vue-next`; catatan: `Users` sudah dipakai di grup `appadmin/menu.ts`). Label domain: `'HR & Kepegawaian'`, sub: `'Karyawan, kehadiran, cuti & penggajian'`.
2. **`modules/appadmin/views/role-menu/RoleMenuView.vue`**:
   - **Wajib** tambahkan `hr: 'HR & Kepegawaian'` ke `DOMAIN_LABELS` dan `'hr'` ke `DOMAIN_ORDER`. Tanpa ini, seluruh menu `hr.*` tidak muncul pada halaman Mapping Role-Menu.
3. **`shared/constants/menu-keys.ts`**:
   - Tambahkan blok terstruktur untuk domain `hr` (sinkron dengan Grup 4, 5, 6, 9):
     - Menu izin approver (tanpa halaman/route): `'hr.approval.employee'`, `'hr.approval.payroll_param'` (dan `'generalaffair.approval.asset'` di blok GA jika Grup 1 O1/O2 disetujui).
     - Menu fondasi/operasional HR sesuai daftar Grup 4–6 (ditambahkan secara bertahap atau disiapkan konstanta kunci dasarnya; setiap entry di `routes.ts` wajib ada di `MENU_KEYS` agar lolos `vue-tsc` via `types/router.d.ts`).
4. **`modules/hr/`**:
   - `modules/hr/menu.ts` — ekspor `hrMenu: DomainConfig` (`id: 'hr'`, `locked: false`, `defaultRoute: '/hr/employees'` atau route HR pertama yang aktif).
   - `modules/hr/routes.ts` — ekspor `hrRoutes: RouteRecordRaw[]` dengan `meta: { domain: 'hr', menu_key: ... }` (tanpa `as MenuKey`).
   - `router/index.ts` — import dan spread `...hrRoutes`.
   - Catatan `AppDomainRail.vue`: domain yang semua `NavItem`-nya belum punya `menu_key` di sesi user otomatis disembunyikan oleh `visibleDomains`, dan jika `hr` belum punya menu aktif saat fase fondasi murni, set `defaultRoute` ke halaman yang sudah dibangun di Grup 4/5/6.

### 3.2 Struktur Backend (`apps_zakat/api-python`, `bff-api`, `report-api`)

| Service | Path Fondasi | Prefix & Konvensi | Keterangan |
|---|---|---|---|
| `api-python` | `apps_zakat/api-python/app/modules/hr/__init__.py` (+ submodul `organization/`, `employees/`, `attendance/`, `leave/`, `authorization/` sesuai Grup 4–6) | `/api/hr/...` (didaftarkan di `app/main.py` dengan `prefix="/api"`) | Pakai `asyncpg` `$n`, `CAST(x AS type)`, `ScopeBranch`, `require_actor`, `safe_error` |
| `bff-api` | `apps_zakat/bff-api/app/modules/hr/__init__.py` (+ router per grup) | `/api/hr/...` (didaftarkan di `app/main.py`) | Setiap route wajib `require_menu(...)`, `resolve_branch` / `branch_scope`, `session_user_id` |
| `report-api` | `apps_zakat/report-api/app/modules/hr/__init__.py` | `/api/hr/report/...` (didaftarkan di `app/main.py` `prefix="/api"`) | Laporan HR (Daftar Karyawan, Rekap Absensi) + `safe_cell()` export `.xlsx` |

---

## 4. Role Parity (`enterprise.peran` & `isf_auth`)

1. **Penambahan 4 Role Legacy di `enterprise.peran`** (`mziss_laz` — idempoten `ON CONFLICT (id_peran) DO NOTHING`):
   - `MGR` — `MANAGER` (`status_peran = 'A'`)
   - `GM` — `GENERAL MANAGER` (`status_peran = 'A'`)
   - `DIR` — `DIREKTUR` (`status_peran = 'A'`)
   - `STAFF` — `STAFF / KARYAWAN` (`status_peran = 'A'`)
2. **Visibilitas di `appadmin` (`RoleMenuView.vue`)**:
   - `apps_zakat/api-python/app/modules/appadmin/service.py:45,179` memfilter `AND EXISTS (SELECT 1 FROM enterprise.listperanuser WHERE id_peran = p.id_peran)`.
   - Konsekuensinya, agar `MGR`/`GM`/`DIR`/`STAFF` bisa dikonfigurasi lewat UI *Mapping Role-Menu*, minimal 1 user dev perlu di-assign ke role tersebut di `enterprise.listperanuser` **atau** filter `EXISTS (listperanuser)` pada `list_role_menu_permission` disesuaikan agar role aktif di `enterprise.peran` tetap tampil (lihat Keputusan Terbuka O4).
3. **Seed Permission Awal (`isf_auth_zakat`)**:
   - Cabut `finance.monitoring.authorization` (`edit`, `tambah`, `hapus`, `detail`) dari `SPVGA`; pertahankan `view`.
   - Berikan `SPVGA` → `hr.approval.employee` (`view`, `edit`, `detail`) + `finance.monitoring.history` (`view`, `detail`).
   - Matriks permission `MGR`, `GM`, `DIR`, `STAFF`, `GA`, `ADM`, `QAC` untuk menu `hr.*` didefinisikan di seed masing-masing grup fitur (Grup 4–6) agar konsisten 3-way (`menu-keys.ts` ↔ `routes.ts` ↔ `isf_auth.menu`).

---

## 5. Keamanan (Checklist A1–F11 & B17)

| ID | Pengendalian Wajib pada Grup 9 |
|---|---|
| **A1–A2** | Semua endpoint BFF `/api/hr/**` wajib `Depends(require_menu("hr...", action=...))`; endpoint otorisasi `/api/finance/monitoring/authorization/**` memakai `_require_decider` / `_check_dynamic_menu` (403 untuk entity tak dikenal). |
| **A3–A4, A11** | Seluruh list, detail by-id, submit, dan approval HR/GA memakai `resolve_branch(request, ...)` / `branch_scope(request)`. Submission update `hr_employee` wajib mengunci cabang asal objek di DB, bukan cabang dari body request. |
| **A5, B5** | `inputer_id` / `authorizer_id` selalu dari session BFF (`session['user_id']`), tidak pernah dari payload client atau fallback `'SYSTEM'`. |
| **A6, B17** | **Gate per-entity `_ENTITY_APPROVER_MENU`**: mencegah `SPVACC`/`SPVKEU` memutuskan atau melihat PII HR/GA, dan mencegah `SPVGA` memutuskan entity keuangan (`allow_entity_type` fail-closed di dalam transaksi `FOR UPDATE` pada `approve`, `reject`, `bulk_approve`, `bulk_reject`). Hak berlebih `SPVGA` di `finance.monitoring.authorization` dicabut via SQL seed. |
| **A7–A10, A12** | Proxy hanya via `internal_client()` (`X-Internal-Token`), path parameter di-`quote(x, safe="")`, upload foto/dokumen HR lewat `read_upload(file, allowed_ext=...)`, CSRF & CORS tidak dilonggarkan. |
| **B1–B4, B11** | Semua query asyncpg memakai placeholder `$1..$n` & `CAST(...)`, sort via whitelist dict, error via `safe_error(e)`, internal auth tidak dikecualikan untuk route `/api/hr/**`. |
| **B6–B9, B12–B15** | Tambah/ubah entity berotorisasi (`HR001`/`HR002`) wajib lewat `save-and-submit` (jalur tulis langsung dihapus); `HOLD_GUARDED_ENTITIES` + `ENTITY_TRANSACTION_CODE` kosong memastikan nol auto-approve; **kanonisasi ID** di `_HOLD_GUARD_PROVIDERS` + `FOR UPDATE`; `maker != checker` ditegakkan di `start_approve`; validasi ulang penuh di dalam dispatcher; **jangan percaya snapshot `before` dari client**. |
| **B16, F8** | Export `.xlsx` HR/GA wajib `safe_cell()` dan hanya mengekspor kolom yang disetujui menu report terkait (tanpa KTP/gaji/rekening di laporan non-payroll). |
| **C1–C9** | Penambahan role `MGR`/`GM`/`DIR`/`STAFF` tetap tunduk pada guard C3/C7 di `appadmin`: actor non-`ADMIN` tidak boleh mengubah izin role sendiri atau role `ADMIN`, dan tidak ada auto-grant ke user tanpa membership tenant. |
| **D1–D4** | Tidak memakai `v-html` untuk data pegawai/submission; tidak ada call langsung ke `:8000`/`:8010`. |
| **E1–E3, F1–F11** | Tidak ada secret/DSN di kode, docs, atau log; `audit.log` & `logger` hanya mencatat metadata (`submission_id`, `employee_id`, `menu_key`, `action`) tanpa PII (KTP, rekening, gaji, alamat, no. HP); `Summary` di `AuthorizationView.vue` tidak menampilkan field PII sensitif; URL tidak membawa NIK/PII di query string. |

---

## 6. Keputusan Terbuka (Butuh Konfirmasi User Sebelum Fase B)

1. **O1 — Granularitas Menu Approver HR & GA (`_ENTITY_APPROVER_MENU`)** *(Rekomendasi: A)*
   - **Opsi A (Rekomendasi):** Pisahkan 2–3 menu izin approver: `hr.approval.employee` (`HR001`/`HR002`), `hr.approval.payroll_param` (`HR005`–`HR011`), dan `generalaffair.approval.asset` (jika Grup 1 O1/O2 memakai otorisasi). Semua di-assign ke `SPVGA`, sehingga tetap modular jika kelak approver Payroll dipisah ke `SPVKEU`/`MGR`.
   - **Opsi B:** Satu menu izin gabungan `hr.approval.all` untuk semua entity HR & GA.
2. **O2 — Wewenang `SPVADM` pada Entity HR/GA** *(Rekomendasi: A)*
   - **Opsi A (Rekomendasi):** Ikuti hardcoded target runtime legacy (`recOtor.id_peran = 'SPVGA'` di seluruh `HR001`–`HR011`) → hanya `SPVGA` yang diberi `hr.approval.*`; `SPVADM` tetap dibatasi dari entity HR/GA oleh `_ENTITY_APPROVER_MENU`.
   - **Opsi B:** Beri `SPVADM` izin `hr.approval.*` juga mengikuti `AllowedGroups='SPVGA;SPVADM'` di `personalia.mnu`.
3. **O3 — Akses `GA` dan `ADM` ke Histori / List Belum Otorisasi (`my-submissions`)** *(Rekomendasi: A)*
   - **Opsi A (Rekomendasi):** Perluas `GET /api/finance/monitoring/authorization/my-submissions/` di BFF agar user yang memiliki minimal satu menu di `_ENTITY_MENU` (seperti `GA` dan `PHP`) bisa melihat submission miliknya sendiri yang difilter ke entity yang boleh dilihatnya, sekaligus pertahankan badge "Menunggu otorisasi" di halaman list modul.
   - **Opsi B:** Beri `GA` `finance.monitoring.authorization:view` (risiko `GA` melihat entity keuangan non-gating kecuali seluruh entity finance ikut digate).
4. **O4 — Visibilitas Role Baru (`MGR`, `GM`, `DIR`, `STAFF`) di `RoleMenuView.vue`** *(Rekomendasi: A)*
   - **Opsi A (Rekomendasi):** Hapus syarat `AND EXISTS (SELECT 1 FROM enterprise.listperanuser ...)` pada `appadmin/service.py` (`list_role_menu_permission`) agar semua role aktif di `enterprise.peran` muncul di UI *Mapping Role-Menu* meskipun user belum di-assign, PLUS seed minimal akun uji dev untuk E2E.
   - **Opsi B:** Pertahankan query `appadmin` apa adanya dan wajib assign minimal 1 user dummy di dev per role baru.
5. **O5 — Ruang Lingkup Entity GA (`fDepreciation`, `fEditFixedAsset`, `fStockOpname`)** *(Rekomendasi: A)*
   - **Opsi A (Rekomendasi):** Siapkan konstanta & dukungan gate GA (`generalaffair.approval.*`) pada arsitektur Grup 9, namun daftarkan `entity_config` & dispatcher-nya di dalam implementasi Grup 1 (Aset Tetap) / Grup 3 (ATK) sesuai keputusan O1/O2 masing-masing grup.
   - **Opsi B:** Wajibkan seluruh entity GA masuk `otorisasi` sekarang juga tanpa menunggu keputusan Grup 1/3.
6. **O6 — Penempatan `ADMIN` di `isf_auth` vs `enterprise.peran`** *(Rekomendasi: A)*
   - **Opsi A (Rekomendasi):** Pertahankan mekanisme `ADM` sebagai role bisnis utama di `enterprise.peran` + `ADMIN` sebagai super-admin operasional `isf_auth` sesuai konvensi proyek saat ini; role baru (`MGR`, `GM`, `DIR`, `STAFF`) di-seed di `enterprise.peran` dengan `status_peran = 'A'`.
   - **Opsi B:** Sinkronkan `ADMIN` ke `enterprise.peran` sekaligus.
7. **O7 — Pending Legacy `HR002` di `enterprise.otorentri` (`id=1576620`)** *(Rekomendasi: A)*
   - **Opsi A (Rekomendasi):** Tidak dimigrasi ke `otorisasi.submission` (mengikuti ADR-0002 D6 karena format serialized packet DAF biner); wajib diselesaikan/ditolak di legacy sebelum cut-over.
   - **Opsi B:** Abaikan / biarkan kadaluarsa di tabel `enterprise.otorentri`.
8. **O8 — Dokumen ADR Baru (`ADR-0003`)** *(Rekomendasi: A)*
   - **Opsi A (Rekomendasi):** Perluas pola ADR-0002 (gate `_ENTITY_APPROVER_MENU` + `_HOLD_GUARD_PROVIDERS`) ke domain `hr` dan `generalaffair` dengan membuat `docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md` saat Fase B disetujui.
   - **Opsi B:** Cukup merujuk ADR-0002 tanpa file ADR baru.
