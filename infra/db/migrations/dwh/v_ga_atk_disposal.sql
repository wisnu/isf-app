-- DWH View: dwh.v_ga_atk_disposal.sql
-- Portal: zakat (mziss_laz / mziss_laz_dev) — modul Personalia/GA belum ada di wakaf.
-- Dipakai oleh: report-api/generalaffair/stationery ( /api/generalaffair/report/stationery-disposal )
-- Discriminator: transactiontype='I', transactionitemtype='I', invtype='N', invtranstype='D'

CREATE OR REPLACE VIEW dwh.v_ga_atk_disposal AS
SELECT
  t.transactionid                              AS transaction_id,
  ti.transactionitemid                         AS transaction_item_id,
  t.transactionno                              AS transaction_no,
  CAST(t.transactiondate AS DATE)              AS transaction_date,
  t.branchcode                                 AS branch_code,
  inv.invid                                    AS inv_id,
  inv.invcode                                  AS inv_code,
  inv.invname                                  AS inv_name,
  u.invunitcode                                AS unit_code,
  CAST(iti.qty AS NUMERIC(18, 2))              AS qty,
  ti.description                               AS item_description,
  t.description                                AS tx_description,
  t.inputuser                                  AS input_user
FROM personalia.transaction t
JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid
JOIN personalia.transactionitem ti      ON ti.transactionid = t.transactionid
JOIN personalia.inventorytransactionitem iti ON iti.transactionitemid = ti.transactionitemid
JOIN personalia.inventory inv           ON inv.invid = iti.invid
LEFT JOIN personalia.inventoryunit u    ON u.invunitid = inv.invunitid
WHERE t.transactiontype = 'I'
  AND ti.transactionitemtype = 'I'
  AND inv.invtype = 'N'
  AND it.invtranstype = 'D'
;

COMMENT ON VIEW dwh.v_ga_atk_disposal IS 'ATK hilang/rusak — satu baris per item (Personalia/GA ATK, portal zakat)';
