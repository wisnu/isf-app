-- [FUND-REPORT] dwh.v_fund_donor — master donatur untuk Laporan Data Donatur (B1) + lookup donatur (B3)
-- Portal: zakat. Sumber: fund.donor ⟕ fund.individualdonor ⟕ fund.enum_varchar (6 enum) ⟕ fund.workarea (x2) ⟕ fund.fieldofwork.
-- Kolom *_label = label enum untuk tampilan; kode asli ada di donor_type/donor_group_code/status_code.
-- branch_code = fund.donor.branchcode (scope cabang). is_default_donor = donor "Hamba Allah" (parameterglobal DEF_DONOR).
-- Filter (donor_type, join_date, branch_code, is_default_donor) dilakukan oleh report-api (bind param).
-- Catatan: donor korporat (fund.corporatedonor) tidak di-JOIN (paritas legacy: kolom korporat hanya dari individualdonor).
-- Apply (oleh user, BUKAN builder): psql -d mziss_laz_dev -f v_fund_donor.sql

CREATE SCHEMA IF NOT EXISTS dwh;

CREATE OR REPLACE VIEW dwh.v_fund_donor AS
SELECT
  d.donorid                                  AS donor_id,
  d.donorno                                  AS donor_no,
  d.donorname                                AS donor_name,
  d.donortype                                AS donor_type,
  CASE d.donortype WHEN 'I' THEN 'Donatur Individu'
                   WHEN 'C' THEN 'Donatur Korporat'
                   ELSE d.donortype END      AS donor_type_label,
  i.workidentitynumber                       AS work_identity_number,
  d.addressstreet                            AS address_street,
  d.addresskelurahan                         AS address_kelurahan,
  d.addresskecamatan                         AS address_kecamatan,
  d.addresscity                              AS address_city,
  d.phonenumber                              AS phone_number,
  i.mobilephone                              AS mobile_phone,
  d.fax                                      AS fax,
  i.email                                    AS email,
  jk.enum_description                        AS gender_label,
  CAST(d.joindate AS DATE)                   AS join_date,
  mr.enum_description                        AS marital_label,
  i.birthplace                               AS birth_place,
  CAST(i.birthdate AS DATE)                  AS birth_date,
  d.npwp                                     AS npwp,
  d.npwz                                     AS npwz,
  d.donorgroup                               AS donor_group_code,
  g.enum_description                         AS donor_group_label,
  d.status                                   AS status_code,
  st.enum_description                        AS status_label,
  em.enum_description                        AS is_internal_employee_label,
  wi.workareaname                            AS work_area_initial_name,
  w.workareaname                             AS work_area_name,
  i.workunit                                 AS work_unit,
  i.workbusinessarea                         AS work_business_area,
  i.workposition                             AS work_position,
  f.fworkname                                AS field_of_work_name,
  es.enum_description                        AS economic_sector_label,
  i.corporatename                            AS corporate_name,
  i.jobposition                              AS job_position,
  i.officeaddress                            AS office_address,
  i.officekelurahan                          AS office_kelurahan,
  i.officekecamatan                          AS office_kecamatan,
  i.officecity                               AS office_city,
  i.officephonenumber                        AS office_phone_number,
  d.branchcode                               AS branch_code,
  (d.donorid = (SELECT CAST(p.nilai_parameter AS INTEGER)
                  FROM transaction.parameterglobal p
                 WHERE p.kode_parameter = 'DEF_DONOR'
                 LIMIT 1))                   AS is_default_donor
FROM fund.donor d
LEFT JOIN fund.individualdonor i ON i.donorid = d.donorid
LEFT JOIN fund.enum_varchar jk ON jk.enum_name = 'eGender'                AND jk.enum_value = i.gender
LEFT JOIN fund.enum_varchar em ON em.enum_name = 'eStatusKaryawanMandiri' AND em.enum_value = i.isinternalemployee
LEFT JOIN fund.enum_varchar mr ON mr.enum_name = 'eMaritalState'          AND mr.enum_value = i.maritalstate
LEFT JOIN fund.enum_varchar st ON st.enum_name = 'eStatus'                AND st.enum_value = d.status
LEFT JOIN fund.enum_varchar g  ON g.enum_name  = 'eDonorGroup'            AND g.enum_value  = d.donorgroup
LEFT JOIN fund.enum_varchar es ON es.enum_name = 'eEconomicSector'        AND es.enum_value = d.economicsector
LEFT JOIN fund.workarea wi ON wi.workareaid = i.workareaidinitial
LEFT JOIN fund.workarea w  ON w.workareaid  = i.workareaid
LEFT JOIN fund.fieldofwork f ON f.fworkid   = i.fworkid;

COMMENT ON VIEW dwh.v_fund_donor IS
'Master donatur (fund.donor + individualdonor + label enum). branch_code = cabang donor; is_default_donor = DEF_DONOR. Dipakai Laporan Data Donatur & lookup donatur.';
