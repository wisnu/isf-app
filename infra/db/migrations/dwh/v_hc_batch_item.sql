-- [FUND-REPORT] dwh.v_hc_batch_item — item batch upload Human Capital (B5 DataDonasi/DonaturBaru/DonaturResign, B6 Rekap)
-- Portal: zakat. Sumber: transaction.humancapitalbatchitem ⋈ humancapitalbatch ⟕ fund.donor.
-- 6 kolom amount terpisah (NULL → 0). batch_date = humancapitalbatch.transactiondate (timestamp; filter B6: >= from AND < to + 1 day).
-- branch_code = cabang donor. is_create_employee_data = iscreateemployeedata ('T' → donatur baru).
-- Index pendukung (opsional): infra/db/migrations/transaction/014_fund_reports_indexes.sql
-- Apply (oleh user): psql -d mziss_laz_dev -f v_hc_batch_item.sql

CREATE SCHEMA IF NOT EXISTS dwh;

CREATE OR REPLACE VIEW dwh.v_hc_batch_item AS
SELECT
  hbi.batchitemid                            AS batch_item_id,
  hbi.batchid                                AS batch_id,
  hb.batchperioddesc                         AS batch_period_desc,
  hb.transactiondate                         AS batch_date,
  hbi.donorid                                AS donor_id,
  d.donorno                                  AS donor_no,
  COALESCE(d.donorname, hbi.name)            AS donor_name,
  hbi.employeenumber                         AS employee_number,
  CAST(COALESCE(hbi.amountzakat, 0)     AS NUMERIC(20,2)) AS amount_zakat,
  CAST(COALESCE(hbi.amountinfaq, 0)     AS NUMERIC(20,2)) AS amount_infaq,
  CAST(COALESCE(hbi.amountanakasuh, 0)  AS NUMERIC(20,2)) AS amount_anak_asuh,
  CAST(COALESCE(hbi.amountanakyatim, 0) AS NUMERIC(20,2)) AS amount_anak_yatim,
  CAST(COALESCE(hbi.amountwakaf, 0)     AS NUMERIC(20,2)) AS amount_wakaf,
  CAST(COALESCE(hbi.amountqurban, 0)    AS NUMERIC(20,2)) AS amount_qurban,
  hbi.iscreateemployeedata                   AS is_create_employee_data,
  d.branchcode                               AS branch_code
FROM transaction.humancapitalbatchitem hbi
JOIN transaction.humancapitalbatch hb ON hb.batchid = hbi.batchid
LEFT JOIN fund.donor d                ON d.donorid = hbi.donorid;

COMMENT ON VIEW dwh.v_hc_batch_item IS
'Item batch upload Human Capital dengan 6 kolom amount (zakat, infaq, anak asuh, anak yatim, wakaf, qurban). branch_code = cabang donor.';
