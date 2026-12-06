# ADR-0003: Otorisasi maker-checker HR/GA, fondasi domain `hr`, dan role parity

**Status**: Diterima (user, 2026-12-06 — O1–O8 semua Opsi A)
**Tanggal**: 2026-12-06
**Portal**: zakat (`mziss_laz`, `isf_auth_zakat`)
**Terkait**: `docs/todos/2026-12-06-010-hr-ga-authorization-parity/` (`MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md`) · ADR-0001 · ADR-0002

## Konteks

Analisis legacy `personalia` (`HR001`–`HR011`, target `id_peran = 'SPVGA'`) menemukan beberapa celah yang harus diselesaikan sebelum implementasi fitur HR dan GA:

1. **Privilege escalation `SPVGA`**: di `isf_auth_zakat_dev`, `SPVGA` memegang `finance.monitoring.authorization` penuh (`detail`, `edit`, `hapus`, `tambah`, `view`), sehingga dapat menyetujui transaksi keuangan lintas modul tanpa wewenang, sementara `SPVGA` belum memiliki `finance.monitoring.history`.
2. **Gate approver per-entity belum mencakup HR/GA**: tanpa `_ENTITY_APPROVER_MENU`, pemegang `finance.monitoring.authorization:edit` (`SPVACC`/`SPVKEU`) berisiko melihat dan menyetujui payload pegawai yang berisi PII (KTP, rekening, gaji pokok, keluarga).
3. **Belum ada fondasi domain `hr`**: belum tersedia struktur modul `modules/hr/` di `api-python`, `bff-api`, `report-api`, dan `web-vue` (`DomainId`, `menu-keys.ts`, `RoleMenuView.vue`, router).
4. **Role parity & visibilitas `appadmin`**: 4 role legacy (`MGR`, `GM`, `DIR`, `STAFF`) belum ada di `enterprise.peran`, dan filter `AND EXISTS (SELECT 1 FROM enterprise.listperanuser ...)` di `appadmin/service.py` menyembunyikan role aktif yang belum memiliki user (`user_count = 0`) dari `RoleMenuView.vue`.
5. **Keterbatasan `my-submissions/`**: pemegang menu entity tanpa `finance.monitoring.authorization:view` (mis. `GA`, `PHP`) belum dapat memanggil `GET /api/finance/monitoring/authorization/my-submissions/` tanpa query `entity_type`.
6. **1 baris pending legacy `HR002`**: terdapat 1 entri `HR002` di `enterprise.otorentri` berformat serialized packet biner DAF yang tidak kompatibel dengan payload JSONB `otorisasi.submission`.

## Keputusan

1. **Granularitas menu izin approver (`O1 = A`)**: memisahkan 3 menu izin (`route_path = NULL`):
   - `hr.approval.employee` (`HR001`–`HR002` data karyawan)
   - `hr.approval.payroll_param` (`HR005`–`HR011` parameter/rencana penggajian)
   - `generalaffair.approval.asset` (otorisasi aset tetap GA)
   Ketiganya di-assign ke `SPVGA` (`view`, `edit`, `detail`), sehingga tetap modular jika kelak approver penggajian dipisah.
2. **Wewenang approver (`O2 = A`)**: hanya `SPVGA` (bukan `SPVADM`) yang diberi `hr.approval.*` dan `generalaffair.approval.asset` mengikuti target runtime legacy `id_peran = 'SPVGA'`. Hak berlebih `SPVGA` (`edit`, `tambah`, `hapus`, `detail`) di `finance.monitoring.authorization` dicabut (sisakan `view`), dan `SPVGA` diberi `finance.monitoring.history` (`view`, `detail`).
3. **Perluasan `my-submissions/` (`O3 = A`)**: `GET /api/finance/monitoring/authorization/my-submissions/` di BFF diperluas agar pemegang minimal satu menu di `_ENTITY_MENU` (seperti `GA`, `PHP`) dapat melihat submission miliknya sendiri tanpa memerlukan `finance.monitoring.authorization:view`, difilter ketat ke `include_entity_type` entity yang memiliki hak `view`.
4. **Visibilitas role aktif (`O4 = A`)**: menghapus syarat `AND EXISTS (SELECT 1 FROM enterprise.listperanuser ...)` pada `appadmin/service.py` (`list_role_menu()`, `list_role_menu_permission()`, dan `export_role_menu_permission_excel()`) agar semua role aktif di `enterprise.peran` (`status_peran = 'A'`) tampil di `RoleMenuView.vue` dan export Excel meskipun `user_count = 0`.
5. **Pemisahan registrasi entity GA (`O5 = A`)**: konstanta `_APPROVER_MENU_GA_ASSET` dan menu izin `generalaffair.approval.asset` disiapkan di Grup 9, namun registrasi `ga_asset_*` (dan `hr_*`) ke `_ENTITY_MENU`, `_ENTITY_APPROVER_MENU`, `ENTITY_APPROVER_MENU`, `otorisasi.entity_config`, serta dispatcher dilakukan di branch masing-masing (Grup 1 untuk GA aset, Grup 5 untuk karyawan, Grup 7/8 untuk payroll) agar fail-closed dan merge antar-branch bersih tanpa konflik.
6. **Role parity & `ADMIN` (`O6 = A`)**: `ADM` tetap role bisnis utama di `enterprise.peran` dan `ADMIN` sebagai super-admin operasional di `isf_auth`; 4 role baru (`MGR`, `GM`, `DIR`, `STAFF`) di-seed secara idempoten ke `enterprise.peran` dengan `status_peran = 'A'`.
7. **Pending legacy `HR002` (`O7 = A`)**: 1 baris pending legacy `HR002` di `enterprise.otorentri` tidak dimigrasi ke `otorisasi.submission`; wajib diselesaikan atau ditolak di aplikasi legacy sebelum cut-over.
8. **Fondasi domain `hr` & standar keamanan (`O8 = A`)**: membentuk kerangka `modules/hr/` di `api-python`, `bff-api`, `report-api`, dan `web-vue` (`DomainId = 'hr'`, `menu-keys.ts`, `RoleMenuView.vue`, router). Setiap entitas HR/GA yang didaftarkan kelak wajib mengikuti pola ADR-0002: terdaftar di `_HOLD_GUARD_PROVIDERS` (tanpa bypass limit), kanonisasi target ID + `SELECT ... FOR UPDATE`, validasi ulang di dispatcher, tanpa snapshot `before` dari client, dan tanpa PII sensitif di log, `audit_log`, maupun summary tabel.

## Konsekuensi

- Urutan deploy wajib dijaga per grup fitur: deploy kode (`api-python` → `bff-api` → `web-vue`) lebih dulu, baru apply `otorisasi.entity_config` (setelah dispatcher & hold guard entity terkait siap), lalu seed `enterprise.peran` & `isf_auth` + logout/login pengguna agar `menus[]` ter-refresh.
- Seluruh perubahan dan seed hanya berlaku untuk Portal Zakat (`apps_zakat/`, `mziss_laz[_dev]`, `isf_auth_zakat[_dev]`); Portal Wakaf tidak disentuh.
