# SUMMARY — Grup 7: Penggajian (Payroll) & Kesehatan/Reimburse (`hr`, Portal Zakat)

**Tanggal:** 2026-12-06 · **Status:** FASE B SELESAI DI BRANCH `feat/hr-payroll` (SQL BELUM APPLY, belum merge ke `dev`) · K1–K6 terkunci (lihat §5) · **Portal:** Zakat (`mziss_laz`, `isf_auth_zakat`)
**Kompleksitas:** **TINGGI** · **Dokumen:** [MIGRATION_ANALYSIS.md](./MIGRATION_ANALYSIS.md) · [specs.md](./specs.md) · [plan.md](./plan.md) · [contract.md](./contract.md)

## 1. Cakupan & Status Kesehatan/Reimburse
- **Penggajian (Aktif di `menus/personalia.mnu` — 7 grup menu, 12 dialog)**:
  - *Parameter*: Grup Parameter (`HR005–HR007`), Item Komponen (`HR008–HR010`), Rencana Gaji (`HR011` saat tambah), Variabel Penggajian (`ParameterGlobal` `tipe_parameter='G'`).
  - *Transaksi & Laporan*: Buat Slip Gaji (`fAddSalaryHistory`), Riwayat & Ubah/Cetak Slip (`fPeragaanSalaryHistory`, `fEditSalaryHistory2`, `fViewSalaryHistory2`, `CetakSlip.py`), serta Laporan Rekap Gaji (`fRekapGajiNew`).
- **Kesehatan & Reimburse (*ORPHANED* dari `menus/personalia.mnu` — 10 dialog)**:
  - Terhapus dari `personalia.mnu` aktif (terakhir ada di `menus/Backup/personalia.mnu`; master `HealthReimbursement` bahkan tidak ada di `Backup`), variabel `reimburse`/`PLAFOND` di `ParameterHitunganGaji.py` dan `CetakSlip.py` dikomentari, dan `fEditPlafondKesehatan` tidak ditemukan.

## 2. Kondisi Aktual DB Dev (`mziss_laz_dev` & `isf_auth_zakat_dev`)
- **Penggajian**: `salaryitemparametergroup` (**2**), `salaryitemparameter` (**12**, semua grup `'Staff'`), `salaryscheme` (**1**, `'STAFF'`), `salaryitemscheme` (**12**), `salaryhistory` (**97** baris tahun `2013–2025`, **0** duplikat `(employeeid, monthperiod, yearperiod)`, seluruhnya valid ke `employee`/`salaryscheme`, cabang `'001'`), `salaryitemhistory` (**1.163** baris, **12 orphan** tanpa parent `salaryhistory`), `parameterglobal` (**11** baris, 8 bertipe `'G'`).
- **Kesehatan**: `healthreimbursement` (**9** tarif grade 2–3), `healthplafond` (**3** baris tahun `'2013'`, **3/3 orphan**), `reimbursementrealization` (**1** baris tahun `'2013'`, **1/1 orphan**).
- **Sequence & Otorisasi**: `personalia.seq_*` sinkron (`seq_salaryhistory=138`, `seq_salaryitemhistory=1507`, `seq_reimbursementrealization=162`), sedangkan `personalia.id_gen` tertinggal. `enterprise.otorparameter` memiliki `HR005–HR011` (`0` histori di `otorentrihistori`); di `isf_auth`, role legacy `MGR/GM/DIR/STAFF/ADMPER/HRD` belum tersedia.

## 3. Integrasi GL & Risiko Keamanan Legacy
- **Integrasi GL (`core/` / `transaction.*`)**: **TIDAK ADA**. Seluruh proses Penggajian & Kesehatan murni internal `personalia.*` (tidak memanggil `CreateJournal` atau `ExternalTransaction`).
- **Risiko Keamanan & Bug Kritis Legacy**:
  1. **RCE `eval()` (`ParameterHitunganGaji.py:216`)** pada string `salaryitemscheme.formula` — wajib diganti AST whitelist parser.
  2. **Kebocoran Nominal Gaji & PII**: `fPeragaanSalaryHistory_intr.py:20-24` men-comment-out cek role sehingga semua akses membuka seluruh gaji; `pMnuHG`/`pMnuGrupParameter`/`pMnuItemParameter`/`pMnuRencanaGaji`/`pMnuGajiPokok`/`pMnuQTunjKesehatan` tanpa `AllowedGroups`.
  3. **Bypass Maker-Checker & Race Condition**: Slip Gaji, `fEditSalaryScheme`, `Aktif/NonAktif`, dan `ParameterGlobal` tanpa otorisasi; Reimburse menghitung 90% di client, tanpa `maker != approver`, tanpa `FOR UPDATE` saat memotong `healthplafond`, dan hard-delete saat ditolak.
  4. **Celah Lain**: Tanpa filter cabang (`individu.branchcode`), SQL/OQL interpolation, export Excel/RTF tanpa `safe_cell()`, serta bug kalkulasi di `fRekapGajiNew_data.py` & `CetakSlipGaji2`.

## 4. Keputusan Terbuka (Menunggu Konfirmasi Sebelum Fase B)
1. **K1 (Kesehatan/Reimburse):** Tunda modul Kesehatan/Reimburse karena *orphaned* di legacy (**rekomendasi**) vs aktifkan penuh di Fase B?
2. **K2 (Maker-Checker):** Terapkan `PENDING → AUTHORIZED/REJECTED` (`maker != approver` + lock edit setelah approve) pada Slip Gaji & parameter (**rekomendasi**) vs CRUD langsung?
3. **K3 (Self-Service & Role):** Batasi ke `ADM/SPVKEU/SPVGA/GA` dulu + opsional `STAFF` baca slip sendiri setelah user-employee mapping siap (**rekomendasi**) vs tanpa self-service?
4. **K4 (Integrasi GL):** Pertahankan internal `personalia.*` pada Fase 1 (**rekomendasi**) vs auto-posting ke `finance.transactions.amil_expense`?
5. **K5 (Formula Engine):** Pertahankan kompatibilitas sintaks `Rb` & variabel eksisting via AST whitelist tanpa `Cuti`/`reimburse` (**rekomendasi**) vs migrasi ke angka tetap?
6. **K6 (Orphan Dev):** Query `salaryitemhistory` wajib `INNER JOIN salaryhistory` & biarkan orphan dev read-only (**rekomendasi**) vs bersihkan langsung di DB dev?

## 5. Keputusan Terkunci & Status Fase B (2026-12-06)
K1=K6 Kesehatan/Reimburse **ditunda** (tidak diimplementasi; 3 tabel orphan tidak disentuh) · K2=K4 parameter & slip lewat `save-and-submit`
(`hr_payroll_param` approver `hr.approval.payroll_param`, `hr_salary_slip` approver `hr.approval.salary_slip` sort_order 512, SPVGA saja) ·
K3=K5 STAFF hanya slip sendiri via `logincorporate` (fail-closed) · K4 tanpa GL · K5 formula AST whitelist (tanpa `eval`) · K6=K9 `INNER JOIN` ·
K10 print HTML + `.xlsx` `safe_cell()`. Kontrak lintas-layer: [contract.md](./contract.md).

**Diimplementasi:** migrasi `personalia/006_hr_payroll_guards.sql`, `dwh/v_hr_payroll_recap.sql`, seed `seed-menu-hr-payroll.sql` (sort_order 1141–1146 & 512) +
`seed-entity-config-hr-payroll.sql`; api-python `hr/payroll/` (formula AST, baca, guard, dispatcher, registrasi core); BFF `hr/payroll.py` + `finance/monitoring.py`;
report-api `hr/payroll_recap` & `hr/payroll_slip`; web-vue 9 halaman + 2 renderer payload otorisasi; `testing/api-e2e/e2e-hr-payroll.sh`.

**Urutan apply (belum dilakukan):** (1) `personalia/006` → `mziss_laz_dev`; (2) `dwh/v_hr_payroll_recap.sql` → `mziss_laz_dev`; (3) `seed-menu-hr-payroll.sql` → `isf_auth_zakat_dev`;
(4) `seed-entity-config-hr-payroll.sql` → `mziss_laz_dev`; (5) restart api-python/bff-api/report-api/web-vue; (6) user logout+login; (7) `testing/api-e2e/e2e-hr-payroll.sh`.
Produksi (`mziss_laz`, `isf_auth_zakat`) hanya setelah dev lulus; **jangan** ke wakaf.

**Test:** api-python 1432 passed/16 skipped · report-api 253 passed · bff-api penuh 1096 passed, 77 error lingkungan lama (`socket.gaierror`) · vue-tsc exit 0 · `bash -n` e2e OK.
