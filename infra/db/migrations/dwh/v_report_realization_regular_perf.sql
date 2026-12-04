-- [PERF][L5] Perbaikan performa dwh.v_report_realization_regular
-- Portal: zakat (mziss_laz)
-- Tanggal: 2026-12-04
--
-- MASALAH
--   SELECT count(*) ... WHERE realization_date BETWEEN '2024-01-01' AND '2026-12-31'
--   butuh 30-105 detik di mziss_laz_dev -> BFF /api/distribution/report/realization-regular
--   timeout (httpx ReadTimeout).
-- PENYEBAB
--   Join `realization r ON r.realizationid IN (SELECT rd2.realizationid FROM realizationdetail rd2
--   WHERE rd2.mustahiqproductid = mp.mustahiqproductid)` adalah subquery BERKORELASI dengan mp.
--   Planner menaruhnya sebagai "Join Filter: SubPlan 1" dan mengeksekusinya per baris hasil join
--   (mp x rd), masing-masing berupa Seq Scan penuh realizationdetail (37 rb baris, tanpa index
--   selain PK) -> O(N x 37k). Filter tanggal (CAST(realizationdate AS DATE)) tidak ikut
--   mengurangi pekerjaan ini.
-- PERBAIKAN
--   Subquery IN itu redundan: baris rd sudah di-join dengan (rd.realizationid = r.realizationid
--   AND rd.mustahiqproductid = mp.mustahiqproductid), sehingga pasangan (r, mp) yang lolos IN
--   persis pasangan yang punya rd. Join ditulis ulang: mp -> rd (mustahiqproductid) -> r
--   (realizationid). Hasil identik (1 baris per rd, tidak ada duplikasi baru); nama, jumlah,
--   dan URUTAN kolom tidak berubah, sehingga CREATE OR REPLACE VIEW valid.
-- DAMPAK (mziss_laz_dev, terukur)
--   count 2024-01-01..2026-12-31 : ~105 detik (timeout 120s tercapai di EXPLAIN ANALYZE) -> ~0,13 detik
--   count 2013-01-01..2016-12-31 : 3,3 detik -> ~0,03 detik; hasil sama (4310 baris)
--
-- Urutan apply: SETELAH v_distribution_reports_branch.sql (kolom branch_code diwarisi dari sana).
--   Index pendukung (opsional, tambahan): program/001_realization_report_indexes.sql.
-- Apply: psql -h localhost -U transaction -d mziss_laz -f infra/db/migrations/dwh/v_report_realization_regular_perf.sql
--   (kredensial dari infra/.env; JANGAN dijalankan otomatis). Hanya portal zakat.
-- Rollback: apply ulang definisi view dari v_distribution_reports_branch.sql
--   (bagian dwh.v_report_realization_regular saja).

CREATE OR REPLACE VIEW dwh.v_report_realization_regular AS
SELECT
    pr.productid                                                               AS product_id,
    pr.productname                                                             AS product_name,
    pgr.productgroupname                                                       AS product_group_name,
    mp.mustahiqproductname                                                     AS mustahiq_product_name,
    c.customername                                                             AS customer_name,
    c.addressstreet                                                            AS address_street,
    r.realizationid                                                            AS realization_id,
    CAST(r.realizationdate AS DATE)                                           AS realization_date,
    r.statusreceivables                                                       AS status_receivables,
    CAST(rd.realizationamount AS FLOAT8)                                      AS realization_amount,
    CAST(COALESCE(s.reportamount, 0) AS FLOAT8)                              AS report_amount,
    COALESCE(s.reportdetailstatus, '0')                                       AS report_detail_status,
    COALESCE(bq.budget_code, '')                                              AS budget_code,
    CASE
        WHEN bq.parent_item_name IS NOT NULL
        THEN CONCAT(bq.item_name, ' - ', bq.parent_item_name)
        ELSE COALESCE(bq.item_name, '')
    END                                                                        AS budget_item_description,
    COALESCE(mp.branchcode, '')                                               AS branch_code
FROM program.product pr
JOIN program.program g               ON g.productid = pr.productid
                                     AND CAST(g.programtype AS VARCHAR) = 'R'
JOIN program.productgroup pgr        ON pgr.productgroupid = pr.productgroupid
JOIN program.mustahiqproduct mp      ON mp.productid = pr.productid
JOIN program.realizationdetail rd    ON rd.mustahiqproductid = mp.mustahiqproductid
JOIN program.realization r           ON r.realizationid = rd.realizationid
JOIN program.mustahiq m              ON m.mustahiqid = mp.mustahiqid
JOIN program.customer c              ON c.customerid = m.customerid
LEFT JOIN program.statusrecrepdetail s ON s.realizationdetailid = rd.realizationdetailid
LEFT JOIN (
    SELECT
        rb.realizationid,
        bdg.budgetcode                       AS budget_code,
        bdi.budgetitemname                   AS item_name,
        bdip.budgetitemname                  AS parent_item_name
    FROM program.realizationbudget rb
    JOIN transaction.budget bdg              ON bdg.budgetid = rb.budgetid
    JOIN transaction.budgetitem bdi          ON bdi.itemid = bdg.itemid
    LEFT JOIN transaction.budgetitem bdip    ON bdip.itemid = bdi.parentitemid
) bq ON bq.realizationid = r.realizationid
;

COMMENT ON VIEW dwh.v_report_realization_regular IS 'Laporan Program Penyaluran Rutin (programtype=R) dengan LPJ status dan anggaran';
