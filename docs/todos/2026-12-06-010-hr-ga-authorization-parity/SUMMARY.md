# SUMMARY — Grup 9: Otorisasi HR/GA, Fondasi Domain `hr` & Role Parity

**Portal:** `zakat` (`mziss_laz`, `isf_auth_zakat`) · **Status:** Fase A (DOCS ONLY) · **Tanggal:** 2026-12-06
**Dokumen:** `MIGRATION_ANALYSIS.md`, `specs.md`, `plan.md` (folder ini). Tidak ada kode/DB diubah.

## 1. Cakupan & Kompleksitas
- **Cakupan:** Integrasi otorisasi HR & GA ke core `otorisasi` mengikuti **ADR-0002**, fondasi domain baru **`hr`** (FE, BFF, `api-python`, `report-api`), dan role parity (`MGR`, `GM`, `DIR`, `STAFF`, `SPVGA`, `GA`, `ADM`, `SPVADM`, `SPVKEU`, `QAC`).
- **Kompleksitas:** **SEDANG–TINGGI** — menyentuh core keamanan `finance/monitoring/authorization` (gate per-entity, pencabutan hak berlebih `SPVGA`, isolasi PII), registrasi domain baru di `web-vue` (`domains.ts`, `RoleMenuView.vue`), dan 4 role baru lintas DB. Rekomendasi model: `inherit`.

## 2. Inventaris Otorisasi Legacy (`docs/legacy-apps/personalia/`)
- **Core `HR` (`enterprise.otorparameter`, 11 kode `HR001`–`HR011`, target `id_peran='SPVGA'`):**
  - **Aktif:** `HR001`/`HR002` (Tambah/Ubah Karyawan), `HR005`–`HR007` (Grup Item Gaji), `HR008`–`HR010` (Item Parameter Gaji), `HR011` (Tambah Skema Gaji — edit/hapus/toggle di legacy masih langsung).
  - **Dead code:** `HR003`/`HR004` (`fInventory_data.py` ATK — runtime `fInventory_intr.py:60` memanggil `simpan` langsung, 0 riwayat di DB).
- **Approval khusus di luar `otorisasi`:** Cuti `offwork` (2 tahap, Grup 6), PA `performanceappraisal` (tanggapan karyawan), Reimburse `reimbursementrealization` (`IsAuthorized`, hanya di `Backup/personalia.mnu`), Depresiasi Aset (`AutoApproval` self-approve di `core/`, Grup 1).
- **CRUD langsung:** Organisasi & parameter HR (Grup 4), karier/kontrak/training (Grup 5), absensi/plafond cuti (Grup 6), dokumen/hubungan eksternal/ATK (Grup 2–3), slip gaji & rekap (Grup 8+).

## 3. Kondisi DB Dev (`mziss_laz_dev` & `isf_auth_zakat_dev`)
- `otorisasi.entity_config`: 23 entitas (`keuangan` 18, `penghimpunan` 5) — **0 entitas HR/GA**.
- `otorisasi.submission`: 10 baris (seluruhnya `penghimpunan`).
- `enterprise.otorentri` (legacy): masih ada **1 pending `HR002`** (`id=1576620`, cabang `001`) + histori `HR001` (`T=10`, `F=1`) & `HR002` (`T=3`). Tidak dimigrasi (ADR-0002 D6).
- **Gap Role:** `enterprise.peran` & `isf_auth.role_menu_permission` punya 15 role; **`MGR`, `GM`, `DIR`, `STAFF` belum ada (0 baris)** di kedua DB. (`ADMPER`/`HRD`/`SVPGA` di popup/backup adalah alias usang/typo).
- **Temuan Keamanan Kritis (`isf_auth_zakat_dev`):** `SPVGA` saat ini memegang **`finance.monitoring.authorization` penuh `{detail, edit, hapus, tambah, view}`** (bisa menyetujui transaksi keuangan!) dan belum punya `finance.monitoring.history`. Di sisi lain, `appadmin/service.py` menyaring role di `RoleMenuView.vue` dengan `EXISTS (listperanuser)` sehingga role baru tanpa user tidak muncul.

## 4. Rancangan Utama (ADR-0002 + Fondasi `hr`)
- **Gate Per-Entity (`_ENTITY_APPROVER_MENU`):** daftarkan `hr_employee` → `hr.approval.employee` (serta `hr_salary_*` & kondisional `ga_asset_*`). `SPVACC`/`SPVKEU` otomatis mendapat `deny_entity_type` & payload HR disembunyikan (PII); `SPVGA` dicabut `edit/tambah/hapus/detail` pada `finance.monitoring.authorization` (sisakan `view`) dan diberi `hr.approval.*` + `finance.monitoring.history` (`view, detail`) sehingga hanya bisa memutus HR/GA (`allow_entity_type` fail-closed).
- **Guard & Anti-Spoof:** semua entity HR/GA masuk `_HOLD_GUARD_PROVIDERS` (kanonisasi ID + `FOR UPDATE`, tanpa limit bypass); **tanpa percaya snapshot `before`** dari client.
- **Fondasi Domain `hr`:** tambah `'hr'` di `domains.ts`, `menu-keys.ts`, `RoleMenuView.vue` (`DOMAIN_LABELS` & `DOMAIN_ORDER`), `modules/hr/`, `router/index.ts`, serta kerangka `api-python`/`bff-api`/`report-api`.

## 5. Keputusan Terbuka (Butuh Konfirmasi User)
1. **O1 (Menu Approver):** Pisah `hr.approval.employee`, `hr.approval.payroll_param`, `generalaffair.approval.asset` *(Rek. A)* vs satu menu gabungan?
2. **O2 (`SPVADM`):** Hanya `SPVGA` sesuai `id_peran` legacy *(Rek. A)* vs beri `SPVADM` hak `hr.approval.*` juga?
3. **O3 (`my-submissions`):** Izinkan pemegang `_ENTITY_MENU` (`GA`, `PHP`) pantau submission miliknya sendiri *(Rek. A)* vs beri `finance.monitoring.authorization:view`?
4. **O4 (Role di `RoleMenuView`):** Hapus filter `EXISTS (listperanuser)` di `appadmin/service.py` agar `MGR/GM/DIR/STAFF` langsung tampil *(Rek. A)* vs wajib user dummy?
5. **O5 (Entity GA):** Siapkan hook GA sekarang, aktifkan `entity_config` saat implementasi Grup 1/3 sesuai keputusan grupnya *(Rek. A)* vs wajibkan semua sekarang?
6. **O6 (`ADMIN` vs `ADM`):** Pertahankan `ADMIN` khusus `isf_auth` & seed `MGR/GM/DIR/STAFF` di `enterprise.peran` *(Rek. A)* vs sinkronkan `ADMIN`?
7. **O7 (Pending Legacy `HR002`):** Selesaikan/tolak di legacy sebelum cut-over, jangan migrasi *(Rek. A)* vs biarkan?
8. **O8 (`ADR-0003`):** Buat `docs/adr/0003-otorisasi-hr-ga-dan-domain-hr.md` saat Fase B disetujui *(Rek. A)* vs rujuk ADR-0002 saja?
