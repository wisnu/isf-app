-- [FUND-REPORT] dwh.v_hc_passed_report — daftar "Donatur Belum SI" per batch HC (B5 sheet DonaturBelumSI)
-- Portal: zakat. Sumber: transaction.humancapitalpassedreport ⋈ fund.donor ⟕ fund.individualdonor
--   ⟕ (PIVOT komitmen per donor: SATU agregat fund.donorcommitment, dijoin sekali — bukan subselect per baris; 350 rb baris).
-- Akun komitmen (DISCRIMINATOR, hardcode legacy): BANK0001 Zakat, BANK0003 Infaq, BANK0005 Anak Asuh,
--   BANK0006 Anak Yatim, BANK0009 Wakaf, BANK0017 Qurban. Bila ada >1 komitmen untuk (donor, akun) dipakai MAX
--   (dev: 1 pasangan duplikat) agar tidak melipatgandakan baris.
-- Beda dari legacy: individualdonor di-LEFT JOIN (legacy inner join; NIP kosong bila donor tak punya individualdonor).
-- branch_code = cabang donor.
-- Apply (oleh user): psql -d mziss_laz_dev -f v_hc_passed_report.sql

CREATE SCHEMA IF NOT EXISTS dwh;

CREATE OR REPLACE VIEW dwh.v_hc_passed_report AS
SELECT
  pr.reportid                                AS report_id,
  pr.batchid                                 AS batch_id,
  pr.donorid                                 AS donor_id,
  d.donorno                                  AS donor_no,
  d.donorname                                AS donor_name,
  i.workidentitynumber                       AS work_identity_number,
  CAST(COALESCE(cm.commitment_zakat, 0)      AS NUMERIC(20,2)) AS commitment_zakat,
  CAST(COALESCE(cm.commitment_infaq, 0)      AS NUMERIC(20,2)) AS commitment_infaq,
  CAST(COALESCE(cm.commitment_anak_asuh, 0)  AS NUMERIC(20,2)) AS commitment_anak_asuh,
  CAST(COALESCE(cm.commitment_anak_yatim, 0) AS NUMERIC(20,2)) AS commitment_anak_yatim,
  CAST(COALESCE(cm.commitment_wakaf, 0)      AS NUMERIC(20,2)) AS commitment_wakaf,
  CAST(COALESCE(cm.commitment_qurban, 0)     AS NUMERIC(20,2)) AS commitment_qurban,
  d.branchcode                               AS branch_code
FROM transaction.humancapitalpassedreport pr
JOIN fund.donor d ON d.donorid = pr.donorid
LEFT JOIN fund.individualdonor i ON i.donorid = pr.donorid
LEFT JOIN (
  SELECT dc.donorid,
         MAX(CASE WHEN dc.accountno = 'BANK0001' THEN dc.commitmentamount END) AS commitment_zakat,
         MAX(CASE WHEN dc.accountno = 'BANK0003' THEN dc.commitmentamount END) AS commitment_infaq,
         MAX(CASE WHEN dc.accountno = 'BANK0005' THEN dc.commitmentamount END) AS commitment_anak_asuh,
         MAX(CASE WHEN dc.accountno = 'BANK0006' THEN dc.commitmentamount END) AS commitment_anak_yatim,
         MAX(CASE WHEN dc.accountno = 'BANK0009' THEN dc.commitmentamount END) AS commitment_wakaf,
         MAX(CASE WHEN dc.accountno = 'BANK0017' THEN dc.commitmentamount END) AS commitment_qurban
    FROM fund.donorcommitment dc
   WHERE dc.accountno IN ('BANK0001','BANK0003','BANK0005','BANK0006','BANK0009','BANK0017')
   GROUP BY dc.donorid
) cm ON cm.donorid = pr.donorid;

COMMENT ON VIEW dwh.v_hc_passed_report IS
'Donatur belum SI per batch HC + pivot komitmen (BANK0001/3/5/6/9/17) lewat satu LEFT JOIN agregat. branch_code = cabang donor.';
