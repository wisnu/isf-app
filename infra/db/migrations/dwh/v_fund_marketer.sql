-- [FUND-REPORT] dwh.v_fund_marketer — master marketer / ZIS Account Manager (B7 Laporan Data ZIS Account Manager)
-- Portal: zakat. Sumber: fund.marketer (dibangun/diisi modul marketer grup lain; dev: 0 baris).
-- join_date = marketer.joindate (Q7: filter tanggal gabung diterapkan oleh report-api). branch_code = marketer.branchcode.
-- Apply (oleh user): psql -d mziss_laz_dev -f v_fund_marketer.sql

CREATE SCHEMA IF NOT EXISTS dwh;

CREATE OR REPLACE VIEW dwh.v_fund_marketer AS
SELECT
  m.marketerid                               AS marketer_id,
  m.marketercode                             AS marketer_code,
  m.marketername                             AS marketer_name,
  m.marketertype                             AS marketer_type,
  m.marketeraddress                          AS marketer_address,
  CAST(m.joindate AS DATE)                   AS join_date,
  m.status                                   AS status,
  m.branchcode                               AS branch_code
FROM fund.marketer m;

COMMENT ON VIEW dwh.v_fund_marketer IS
'Master marketer (ZIS Account Manager) dari fund.marketer. marketer_type E=Eksternal, I=Internal.';
