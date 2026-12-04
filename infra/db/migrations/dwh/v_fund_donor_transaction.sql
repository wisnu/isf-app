-- [FUND-REPORT] dwh.v_fund_donor_transaction — transaksi penghimpunan per donatur (B2 Top Donatur, B3 Transaksi Per Donatur)
-- Portal: zakat. Sumber: accounttransactionitem(accounttitype='D', donorid NOT NULL) ⋈ transactionitem ⋈ transaction ⋈ fund.donor
--   ⟕ fund.individualdonor ⟕ transaction.financialaccount.
-- amount        = transactionitem.amount MENTAH (paritas legacy B2/B3, tanpa tanda mutasi).
-- signed_amount = mutationtype 'D' (pengurang) → negatif.
-- branch_code   = cabang DONOR (fund.donor.branchcode; paritas legacy B2), bukan cabang transaksi.
-- authstatus disimpan apa adanya; report-api memfilter authstatus='T' (keputusan Q3).
-- actual_date = timestamp asli (filter rentang oleh report-api: >= from AND < to + 1 day).
-- Apply (oleh user): psql -d mziss_laz_dev -f v_fund_donor_transaction.sql

CREATE SCHEMA IF NOT EXISTS dwh;

CREATE OR REPLACE VIEW dwh.v_fund_donor_transaction AS
SELECT
  a.transactionitemid                        AS transaction_item_id,
  t.transactionid                            AS transaction_id,
  t.actualdate                               AS actual_date,
  d.branchcode                               AS branch_code,
  d.donorid                                  AS donor_id,
  d.donorno                                  AS donor_no,
  d.donorname                                AS donor_name,
  d.donortype                                AS donor_type,
  d.donorgroup                               AS donor_group,
  i.workidentitynumber                       AS work_identity_number,
  t.transactioncode                          AS transaction_code,
  t.transactionno                            AS transaction_no,
  t.referenceno                              AS reference_no,
  t.description                              AS description,
  t.inputer                                  AS inputer,
  a.accountno                                AS account_no,
  fa.accountname                             AS account_name,
  ti.mutationtype                            AS mutation_type,
  ti.amount                                  AS amount,
  CAST(CASE WHEN ti.mutationtype = 'D' THEN -ti.amount ELSE ti.amount END AS NUMERIC(20,2)) AS signed_amount,
  t.authstatus                               AS authstatus,
  (d.donorid = (SELECT CAST(p.nilai_parameter AS INTEGER)
                  FROM transaction.parameterglobal p
                 WHERE p.kode_parameter = 'DEF_DONOR'
                 LIMIT 1))                   AS is_default_donor
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem ti ON ti.transactionitemid = a.transactionitemid
JOIN transaction.transaction t      ON t.transactionid = ti.transactionid
JOIN fund.donor d                   ON d.donorid = a.donorid
LEFT JOIN fund.individualdonor i    ON i.donorid = d.donorid
LEFT JOIN transaction.financialaccount fa ON fa.accountno = a.accountno
WHERE a.accounttitype = 'D'
  AND a.donorid IS NOT NULL;

COMMENT ON VIEW dwh.v_fund_donor_transaction IS
'Transaksi penghimpunan per donatur (accounttitype D). amount mentah; signed_amount mutasi D negatif. branch_code = cabang donor. Filter authstatus oleh report-api.';
