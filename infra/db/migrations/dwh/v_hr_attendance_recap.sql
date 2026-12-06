-- DWH View: Rekapitulasi Absensi (`hr`, Grup 6) — parity fLapRekapAbsensi (tanpa nominal rupiah)
-- Portal: zakat (mziss_laz / mziss_laz_dev) — JANGAN apply ke mziss_wakaf.
-- Dipakai oleh: report-api /api/hr/report/attendance-recap (+ export.xlsx), agregasi di report-api
--   (SUM CASE per attendance_status pada rentang attendance_date).
-- Prasyarat: migrasi personalia/005_hr_attendance_leave.sql.
--
-- Keamanan: SENGAJA TANPA gaji, nominal tunjangan/lembur, NIK, rekening, tanggal lahir, kontak pribadi.
-- Granularitas: 1 baris = 1 baris absensi (personalia.attendance). Scope cabang lewat kolom branch_code (A11).
-- Kolom baru hanya boleh ditambah di akhir (CREATE OR REPLACE VIEW) setelah review PII.

CREATE OR REPLACE VIEW dwh.v_hr_attendance_recap AS
SELECT
  a.attendanceid                              AS attendance_id,
  CAST(a.attendancedate AS DATE)              AS attendance_date,
  e.employeeid                                AS employee_id,
  i.individuname                              AS employee_name,
  i.branchcode                                AS branch_code,
  bl.branchname                               AS branch_name,
  e.workunitid                                AS work_unit_id,
  wu.description                              AS work_unit_name,
  e.positionid                                AS position_id,
  p.description                               AS position_name,
  a.attendancestatus                          AS attendance_status,
  a.arrivalstatus                             AS arrival_status,
  a.attendancesymbol                          AS attendance_symbol,
  a.arrivetime                                AS arrive_time,
  a.returntime                                AS return_time,
  CAST(a.arriveovertime AS NUMERIC(10, 2))    AS late_hours,
  a.arriveovertimeminute                      AS late_minutes,
  CAST(a.totalovertime AS NUMERIC(10, 2))     AS total_overtime
FROM personalia.attendance a
INNER JOIN personalia.employee e
  ON e.employeeid = a.employeeid
INNER JOIN personalia.individu i
  ON i.individuid = e.individuid
LEFT JOIN personalia.workunit wu
  ON wu.workunitid = e.workunitid
LEFT JOIN personalia."position" p
  ON p.positionid = e.positionid
LEFT JOIN transaction.branchlocation bl
  ON bl.branch_code = i.branchcode;

COMMENT ON VIEW dwh.v_hr_attendance_recap IS 'Rekap absensi per baris (hr, portal zakat) — tanpa nominal rupiah, scope via branch_code';
