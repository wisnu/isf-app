-- [FUND-REPORT] dwh.v_fund_collection_by_product — realisasi penghimpunan per produk (B4 Laporan Target Penghimpunan)
-- Portal: zakat. Sumber: accounttransactionitem(accounttitype='D') ⋈ productaccount ⋈ product ⋈ transactionitem ⋈ transaction.
-- signed_amount = mutationtype 'D' (pengurang) → negatif (paritas legacy B4/B8).
-- year = tahun actualdate (Q2: realisasi per tahun target, bukan all-time).
-- branch_code = cabang transaksi (transactionitem.branchcode). authstatus disaring oleh report-api ('T').
-- Apply (oleh user): psql -d mziss_laz_dev -f v_fund_collection_by_product.sql

CREATE SCHEMA IF NOT EXISTS dwh;

CREATE OR REPLACE VIEW dwh.v_fund_collection_by_product AS
SELECT
  a.transactionitemid                        AS transaction_item_id,
  t.actualdate                               AS actual_date,
  CAST(EXTRACT(YEAR FROM t.actualdate) AS INTEGER) AS year,
  ti.branchcode                              AS branch_code,
  p.productid                                AS product_id,
  p.productname                              AS product_name,
  p.producttype                              AS product_type,
  t.marketerid                               AS marketer_id,
  ti.mutationtype                            AS mutation_type,
  CAST(CASE WHEN ti.mutationtype = 'D' THEN -ti.amount ELSE ti.amount END AS NUMERIC(20,2)) AS signed_amount,
  t.authstatus                               AS authstatus
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem ti ON ti.transactionitemid = a.transactionitemid
JOIN transaction.transaction t      ON t.transactionid = ti.transactionid
JOIN transaction.productaccount pa  ON pa.accountno = a.accountno
JOIN transaction.product p          ON p.productid = pa.productid
WHERE a.accounttitype = 'D';

COMMENT ON VIEW dwh.v_fund_collection_by_product IS
'Realisasi penghimpunan per produk (accounttitype D via productaccount). signed_amount mutasi D negatif; year = tahun actualdate.';
