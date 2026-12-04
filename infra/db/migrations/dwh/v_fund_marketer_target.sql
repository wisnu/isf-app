-- [FUND-REPORT] dwh.v_fund_marketer_target — target & realisasi per marketer × tahun (B8 Laporan Target ZIS Account Manager)
-- Portal: zakat. Sumber: fund.marketer ⟕ fund.marketertarget ⟕ agregat realisasi penghimpunan per (marketerid, tahun).
-- Grain: SEMUA marketer × tahun 2000..2100 (generate_series) — paritas legacy (semua marketer tampil, target/realisasi NULL → 0).
-- SELALU filter `year = $n` (dan branch_code) di report-api; predikat tahun didorong ke subquery agregat oleh planner.
-- realization_amount = SUM(CASE mutationtype 'D' → -amount ELSE amount) atas accounttitype 'D', tahun = year(actualdate),
--   HANYA transaksi authstatus='T' (Q3; agregat sehingga filter di-embed di view). Tidak dibatasi cabang transaksi
--   (branch_code = cabang marketer; paritas legacy tanpa filter cabang transaksi).
-- target_amount = marketertarget.targetamount (bila >1 baris per marketer-tahun → SUM).
-- DEV: fund.marketer 0 baris dan transaction.marketerid NULL semua → view kosong/0 sampai modul marketer terisi.
-- Apply (oleh user): psql -d mziss_laz_dev -f v_fund_marketer_target.sql

CREATE SCHEMA IF NOT EXISTS dwh;

CREATE OR REPLACE VIEW dwh.v_fund_marketer_target AS
SELECT
  m.marketerid                               AS marketer_id,
  m.marketercode                             AS marketer_code,
  m.marketername                             AS marketer_name,
  m.marketertype                             AS marketer_type,
  m.branchcode                               AS branch_code,
  y.year                                     AS year,
  CAST(COALESCE(mt.target_amount, 0)      AS NUMERIC(20,2)) AS target_amount,
  CAST(COALESCE(rz.realization_amount, 0) AS NUMERIC(20,2)) AS realization_amount
FROM fund.marketer m
CROSS JOIN (SELECT CAST(g AS INTEGER) AS year FROM generate_series(2000, 2100) AS g) y
LEFT JOIN (
  SELECT x.marketerid, x.year, SUM(x.targetamount) AS target_amount
    FROM fund.marketertarget x
   GROUP BY x.marketerid, x.year
) mt ON mt.marketerid = m.marketerid AND mt.year = y.year
LEFT JOIN (
  SELECT t.marketerid,
         CAST(EXTRACT(YEAR FROM t.actualdate) AS INTEGER) AS year,
         SUM(CASE WHEN ti.mutationtype = 'D' THEN -ti.amount ELSE ti.amount END) AS realization_amount
    FROM transaction.transaction t
    JOIN transaction.transactionitem ti ON ti.transactionid = t.transactionid
    JOIN transaction.accounttransactionitem a ON a.transactionitemid = ti.transactionitemid
   WHERE a.accounttitype = 'D'
     AND t.marketerid IS NOT NULL
     AND t.authstatus = 'T'
   GROUP BY t.marketerid, CAST(EXTRACT(YEAR FROM t.actualdate) AS INTEGER)
) rz ON rz.marketerid = m.marketerid AND rz.year = y.year;

COMMENT ON VIEW dwh.v_fund_marketer_target IS
'Target & realisasi per marketer × tahun (2000..2100). Realisasi hanya authstatus T. Wajib filter year.';
