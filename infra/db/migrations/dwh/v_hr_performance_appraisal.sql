-- DWH View: dwh.v_hr_performance_appraisal.sql
-- Portal: zakat (mziss_laz / mziss_laz_dev) — modul Personalia belum ada di wakaf.
-- Dipakai oleh: report-api/hr (ringkasan penilaian kinerja per karyawan/periode)
-- Catatan keamanan: TANPA lastsalary, TANPA isi anotasi (appraisalannotation/opinionannotation), TANPA path file.
--   Kolom branch_code wajib dipakai report-api untuk filter cabang (scope via personalia.individu.branchcode).

CREATE OR REPLACE VIEW dwh.v_hr_performance_appraisal AS
SELECT
  pa.performanceappraisalid                    AS appraisal_id,
  pa.employeeid                                AS employee_id,
  ind.individuname                             AS employee_name,
  COALESCE(wu.description, pa.workunit)        AS work_unit,
  pa.yearperiod                                AS year_period,
  CAST(pa.appraisaldate AS DATE)               AS appraisal_date,
  CAST(pa.totalvalue AS NUMERIC(10, 2))        AS total_value,
  pa.generalvaluescale                         AS general_value_scale,
  pa.employeeopinion                           AS employee_opinion,
  pa.evaluatoremployee                         AS evaluator_employee_id,
  ind.branchcode                               AS branch_code
FROM personalia.performanceappraisal pa
JOIN personalia.employee e         ON e.employeeid = pa.employeeid
JOIN personalia.individu ind       ON ind.individuid = e.individuid
LEFT JOIN personalia.workunit wu   ON wu.workunitid = pa.workunit
;

COMMENT ON VIEW dwh.v_hr_performance_appraisal IS 'Ringkasan penilaian kinerja per karyawan/periode (tanpa gaji & anotasi) — Personalia HR, portal zakat';
