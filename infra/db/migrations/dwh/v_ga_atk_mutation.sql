-- DWH View: dwh.v_ga_atk_mutation.sql
-- Portal: zakat (mziss_laz / mziss_laz_dev)
-- Dipakai oleh: report-api Lap. Rekap ATK (/api/generalaffair/report/stationery-recap)
-- Mutasi terpadu R/T/U/D/S per item; signed_qty: R:+qty, T/U/D:-qty, S: qty - qty_before.
-- transaction_id disertakan agar rekap dapat membatasi transaksi pada hari opname yang sama.

CREATE OR REPLACE VIEW dwh.v_ga_atk_mutation AS
SELECT
  inv.invid                                    AS inv_id,
  inv.invcode                                  AS inv_code,
  inv.invname                                  AS inv_name,
  u.invunitcode                                AS unit_code,
  t.branchcode                                 AS branch_code,
  t.transactionid                              AS transaction_id,
  CAST(t.transactiondate AS DATE)              AS transaction_date,
  it.invtranstype                              AS inv_trans_type,
  CAST(iti.qty AS NUMERIC(18, 2))              AS qty,
  CAST(COALESCE(iti.qtybefore, 0) AS NUMERIC(18, 2)) AS qty_before,
  CAST(CASE it.invtranstype
         WHEN 'R' THEN iti.qty
         WHEN 'S' THEN iti.qty - COALESCE(iti.qtybefore, 0)
         ELSE -iti.qty
       END AS NUMERIC(18, 2))                  AS signed_qty
FROM personalia.transaction t
JOIN personalia.inventorytransaction it ON it.transactionid = t.transactionid
JOIN personalia.transactionitem ti      ON ti.transactionid = t.transactionid
JOIN personalia.inventorytransactionitem iti ON iti.transactionitemid = ti.transactionitemid
JOIN personalia.inventory inv           ON inv.invid = iti.invid
LEFT JOIN personalia.inventoryunit u    ON u.invunitid = inv.invunitid
WHERE t.transactiontype = 'I'
  AND ti.transactionitemtype = 'I'
  AND inv.invtype = 'N'
  AND it.invtranstype IN ('R', 'T', 'U', 'D', 'S')
;

COMMENT ON VIEW dwh.v_ga_atk_mutation IS 'Mutasi ATK terpadu R/T/U/D/S per item (dasar Rekap ATK, portal zakat)';
