-- [FUND-REPORT] dwh.v_fund_collection_target — target penghimpunan per periode × produk (B4)
-- Portal: zakat. Sumber: transaction.product (C/Z, isdetail 'T') CROSS JOIN fund.colltargetperiod ⟕ fund.colltarget.
-- PERBAIKAN bug LEFT JOIN legacy: join colltarget per PERIODE (c.periodid = per.periodid) sehingga target periode lain tidak bocor.
-- Semua produk detail C/Z muncul untuk tiap periode; target NULL → 0.
-- branch_code: target bersifat GLOBAL (Q8) → NULL (kolom disediakan demi konsistensi view).
-- Apply (oleh user): psql -d mziss_laz_dev -f v_fund_collection_target.sql

CREATE SCHEMA IF NOT EXISTS dwh;

CREATE OR REPLACE VIEW dwh.v_fund_collection_target AS
SELECT
  per.periodid                               AS period_id,
  per.periodvalue                            AS period_year,
  per.periode_code                           AS period_code,
  p.productid                                AS product_id,
  p.productname                              AS product_name,
  CAST(COALESCE(c.targetamount, 0) AS NUMERIC(20,2)) AS target_amount,
  CAST(NULL AS VARCHAR(5))                   AS branch_code
FROM transaction.product p
CROSS JOIN fund.colltargetperiod per
LEFT JOIN fund.colltarget c
       ON c.productid = p.productid
      AND c.periodid  = per.periodid
WHERE p.producttype IN ('C', 'Z')
  AND p.isdetail = 'T';

COMMENT ON VIEW dwh.v_fund_collection_target IS
'Target penghimpunan per periode × produk (C/Z detail), join colltarget per periode. Target global (branch_code NULL).';
