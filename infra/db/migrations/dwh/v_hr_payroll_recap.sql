-- DWH View: dwh.v_hr_payroll_recap — Rekap Gaji Karyawan (`hr`, Grup 7) — parity fRekapGajiNew (bug legacy diperbaiki)
-- Portal: zakat (mziss_laz / mziss_laz_dev) — JANGAN apply ke mziss_wakaf.
-- Dipakai oleh: report-api /api/hr/report/payroll-recap (+ export.xlsx); filter wajib month_period + year_period,
--   scope cabang lewat branch_code (A11).
-- Dibuat: 2026-12-06  (tag [PERSONALIA-MIGRATION]); kontrak: docs/todos/2026-12-06-008-hr-payroll-reimbursement/contract.md §4
--
-- URUTAN APPLY: personalia/006_hr_payroll_guards.sql -> view ini (mziss_laz_dev) -> seed-menu-hr-payroll.sql
--   (isf_auth_zakat_dev) -> seed-entity-config-hr-payroll.sql (mziss_laz_dev). Idempoten (CREATE OR REPLACE VIEW).
--   Kolom baru di masa depan WAJIB ditambah di AKHIR daftar SELECT (aturan CREATE OR REPLACE VIEW).
--
-- Keamanan: SENGAJA TANPA identitynumber, accountno, email, foto & data keluarga (F6/F8). Berisi nominal gaji ->
--   hanya boleh dibaca report-api setelah require_menu('hr.report.payroll-recap') + filter branch_code.
--   Tidak ada kolom auth_status: seluruh baris salaryhistory adalah slip terotorisasi (otorisasi lewat
--   otorisasi.submission; dispatcher baru menulis baris setelah AUTHORIZED).
--
-- Aturan agregasi (memperbaiki bug legacy fRekapGajiNew_data.py):
--   * salaryitemhistory selalu INNER JOIN salaryhistory (baris yatim item tanpa header TIDAK ikut; dev: 12 baris/1 header).
--   * Item arah 'M' = pendapatan, 'P' = potongan, 'M;P' = masuk KEDUANYA (mis. Dana Pensiun, Jamsostek).
--   * gross_salary = SEMUA item pendapatan (Gaji Pokok SELALU termasuk; Potongan QH tidak pernah masuk gross).
--   * total_deduction = SEMUA item potongan; net_salary = gross_salary - total_deduction (dihitung ulang dari item,
--     bukan salaryhistory.salaryvalue — 9 slip historis 2013-2016 di dev memiliki selisih pembulatan legacy).
--   * qardhul_hasan_deduction dan dplk_deduction dipetakan terpisah (legacy menimpa kolom Zakat dengan Dana Pensiun).
--   * Pemetaan kolom berdasarkan NAMA item skema (salaryitemscheme.salaryitemschemename, huruf kecil); item yang tidak
--     cocok jatuh ke other_income / other_deduction sehingga total tidak pernah hilang.
--   * Satu baris per slip (salaryhistory): agregat per header dulu, baru di-join (tanpa penggandaan baris).
--   * Unit kerja & jabatan memakai snapshot saat slip dibuat (salaryhistory.workunit/position = ID), fallback ke employee.
--   * Cabang dari individu.branchcode; nama cabang dari transaction.branchlocation (LEFT JOIN).

CREATE OR REPLACE VIEW dwh.v_hr_payroll_recap AS
SELECT
  h.salaryhistoryid                                  AS salary_history_id,
  h.employeeid                                       AS employee_id,
  i.individuname                                     AS employee_name,
  h.monthperiod                                      AS month_period,
  CASE WHEN h.yearperiod ~ '^[0-9]{4}$'
       THEN CAST(h.yearperiod AS INTEGER) END        AS year_period,
  CAST(h.salaryreceiveddate AS DATE)                 AS received_date,
  h.salaryschemeid                                   AS salary_scheme_id,
  ss.salaryschemename                                AS scheme_name,
  COALESCE(NULLIF(h.position, ''), e.positionid)     AS position_id,
  p.description                                      AS position_name,
  COALESCE(NULLIF(h.workunit, ''), e.workunitid)     AS work_unit_id,
  wu.description                                     AS work_unit_name,
  CAST(COALESCE(a.basic_salary, 0)            AS NUMERIC(20, 4)) AS basic_salary,
  CAST(COALESCE(a.attendance_allowance, 0)    AS NUMERIC(20, 4)) AS attendance_allowance,
  CAST(COALESCE(a.dplk_allowance, 0)          AS NUMERIC(20, 4)) AS dplk_allowance,
  CAST(COALESCE(a.phone_allowance, 0)         AS NUMERIC(20, 4)) AS phone_allowance,
  CAST(COALESCE(a.overtime_pay, 0)            AS NUMERIC(20, 4)) AS overtime_pay,
  CAST(COALESCE(a.meal_allowance, 0)          AS NUMERIC(20, 4)) AS meal_allowance,
  CAST(COALESCE(a.jamsostek_allowance, 0)     AS NUMERIC(20, 4)) AS jamsostek_allowance,
  CAST(COALESCE(a.income_total, 0)
     - COALESCE(a.basic_salary, 0)
     - COALESCE(a.attendance_allowance, 0)
     - COALESCE(a.dplk_allowance, 0)
     - COALESCE(a.phone_allowance, 0)
     - COALESCE(a.overtime_pay, 0)
     - COALESCE(a.meal_allowance, 0)
     - COALESCE(a.jamsostek_allowance, 0)     AS NUMERIC(20, 4)) AS other_income,
  CAST(COALESCE(a.income_total, 0)            AS NUMERIC(20, 4)) AS gross_salary,
  CAST(COALESCE(a.dplk_deduction, 0)          AS NUMERIC(20, 4)) AS dplk_deduction,
  CAST(COALESCE(a.jamsostek_deduction, 0)     AS NUMERIC(20, 4)) AS jamsostek_deduction,
  CAST(COALESCE(a.qh_deduction, 0)            AS NUMERIC(20, 4)) AS qardhul_hasan_deduction,
  CAST(COALESCE(a.tax_deduction, 0)           AS NUMERIC(20, 4)) AS tax_deduction,
  CAST(COALESCE(a.deduction_total, 0)
     - COALESCE(a.dplk_deduction, 0)
     - COALESCE(a.jamsostek_deduction, 0)
     - COALESCE(a.qh_deduction, 0)
     - COALESCE(a.tax_deduction, 0)           AS NUMERIC(20, 4)) AS other_deduction,
  CAST(COALESCE(a.deduction_total, 0)         AS NUMERIC(20, 4)) AS total_deduction,
  CAST(COALESCE(a.income_total, 0)
     - COALESCE(a.deduction_total, 0)         AS NUMERIC(20, 4)) AS net_salary,
  i.branchcode                                       AS branch_code,
  b.branchname                                       AS branch_name
FROM personalia.salaryhistory h
INNER JOIN personalia.employee e
  ON e.employeeid = h.employeeid
INNER JOIN personalia.individu i
  ON i.individuid = e.individuid
LEFT JOIN personalia.salaryscheme ss
  ON ss.salaryschemeid = h.salaryschemeid
LEFT JOIN personalia.workunit wu
  ON wu.workunitid = COALESCE(NULLIF(h.workunit, ''), e.workunitid)
LEFT JOIN personalia.position p
  ON p.positionid = COALESCE(NULLIF(h.position, ''), e.positionid)
LEFT JOIN transaction.branchlocation b
  ON b.branch_code = i.branchcode
LEFT JOIN (
  SELECT
    ih.salaryhistoryid AS salary_history_id,
    SUM(CASE WHEN x.is_income THEN x.amount ELSE 0 END)                                         AS income_total,
    SUM(CASE WHEN x.is_deduction THEN x.amount ELSE 0 END)                                      AS deduction_total,
    SUM(CASE WHEN x.is_income AND x.item_key = 'gaji pokok' THEN x.amount ELSE 0 END)           AS basic_salary,
    SUM(CASE WHEN x.is_income AND x.item_key LIKE 'tunjangan kehadiran%' THEN x.amount ELSE 0 END) AS attendance_allowance,
    SUM(CASE WHEN x.is_income AND (x.item_key LIKE '%dana pensiun%' OR x.item_key LIKE '%dplk%')
             THEN x.amount ELSE 0 END)                                                          AS dplk_allowance,
    SUM(CASE WHEN x.is_income AND x.item_key LIKE '%pulsa%' THEN x.amount ELSE 0 END)           AS phone_allowance,
    SUM(CASE WHEN x.is_income AND x.item_key LIKE '%lembur%' THEN x.amount ELSE 0 END)          AS overtime_pay,
    SUM(CASE WHEN x.is_income AND x.item_key LIKE 'uang makan%' THEN x.amount ELSE 0 END)       AS meal_allowance,
    SUM(CASE WHEN x.is_income AND x.item_key LIKE '%jamsostek%' THEN x.amount ELSE 0 END)       AS jamsostek_allowance,
    SUM(CASE WHEN x.is_deduction AND (x.item_key LIKE '%dana pensiun%' OR x.item_key LIKE '%dplk%')
             THEN x.amount ELSE 0 END)                                                          AS dplk_deduction,
    SUM(CASE WHEN x.is_deduction AND x.item_key LIKE '%jamsostek%' THEN x.amount ELSE 0 END)    AS jamsostek_deduction,
    SUM(CASE WHEN x.is_deduction AND (x.item_key LIKE '%q hasan%' OR x.item_key LIKE '%qardh%'
                                      OR x.item_key LIKE '%potongan qh%')
             THEN x.amount ELSE 0 END)                                                          AS qh_deduction,
    SUM(CASE WHEN x.is_deduction AND (x.item_key = 'pajak' OR x.item_key LIKE '%pph%')
             THEN x.amount ELSE 0 END)                                                          AS tax_deduction
  FROM personalia.salaryitemhistory ih
  INNER JOIN personalia.salaryhistory hh
    ON hh.salaryhistoryid = ih.salaryhistoryid
  LEFT JOIN personalia.salaryitemscheme sis
    ON sis.salaryitemschemeid = ih.salaryitemschemeid
  CROSS JOIN LATERAL (
    SELECT
      LOWER(COALESCE(sis.salaryitemschemename, ''))                          AS item_key,
      CAST(COALESCE(ih.salaryitemvalue, 0) AS NUMERIC(20, 4))                AS amount,
      COALESCE(ih.description, sis.description, '') IN ('M', 'M;P')          AS is_income,
      COALESCE(ih.description, sis.description, '') IN ('P', 'M;P')          AS is_deduction
  ) x
  GROUP BY ih.salaryhistoryid
) a
  ON a.salary_history_id = h.salaryhistoryid;

COMMENT ON VIEW dwh.v_hr_payroll_recap IS 'Rekap Gaji Karyawan (hr, portal zakat): 1 baris per slip terotorisasi; item M;P masuk pendapatan & potongan; tanpa NIK/rekening; filter cabang via branch_code';
