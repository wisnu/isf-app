-- DWH View: Daftar Karyawan (`hr`, Grup 5) — parity fDaftarKaryawan
-- Portal: zakat (mziss_laz / mziss_laz_dev) — JANGAN apply ke mziss_wakaf.
-- Dipakai oleh: report-api /api/hr/report/employee-list (+ export.xlsx)
--
-- Keamanan: SENGAJA TANPA basicsalary, identitynumber, identitytype, accountno, foto, email, dan data keluarga.
-- Kolom baru hanya boleh ditambah setelah review PII. Scope cabang lewat kolom branch_code.

CREATE OR REPLACE VIEW dwh.v_hr_employee_list AS
SELECT
  e.employeeid                          AS employee_id,
  i.individuname                        AS full_name,
  i.gender                              AS gender,
  i.mobilenumberpersonal                AS mobile_phone,
  e.rank                                AS rank,
  i.addressstreet                       AS address_street,
  i.addresskelurahan                    AS address_kelurahan,
  i.addresskecamatan                    AS address_kecamatan,
  i.addresscity                         AS address_city,
  e.workunitid                          AS work_unit_id,
  wu.description                        AS work_unit_name,
  e.positionid                          AS position_id,
  p.description                         AS position_name,
  e.employeestatus                      AS employment_status,
  e.isactive                            AS is_active,
  CAST(e.employeeentrydate AS DATE)     AS entry_date,
  i.individustatus                      AS individu_status,
  i.branchcode                          AS branch_code
FROM personalia.employee e
INNER JOIN personalia.individu i
  ON i.individuid = e.individuid
LEFT JOIN personalia.workunit wu
  ON wu.workunitid = e.workunitid
LEFT JOIN personalia.position p
  ON p.positionid = e.positionid;

COMMENT ON VIEW dwh.v_hr_employee_list IS 'Laporan Daftar Karyawan (hr, portal zakat) — tanpa gaji/NIK/rekening';
