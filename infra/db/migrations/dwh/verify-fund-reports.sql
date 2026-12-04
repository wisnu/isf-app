-- [FUND-REPORT] Verifikasi SELECT-only view laporan penghimpunan (jalankan user SETELAH view diapply).
-- psql -d mziss_laz_dev -f verify-fund-reports.sql   (tidak ada INSERT/UPDATE/DELETE/DDL)
-- Nilai referensi dev (2026-12-04) di komentar: bandingkan, bukan assert.

\echo '== 1. Jumlah baris per view =='
SELECT 'v_fund_donor'               AS view_name, COUNT(*) AS n FROM dwh.v_fund_donor               -- dev 73246
UNION ALL SELECT 'v_fund_donor_transaction',   COUNT(*) FROM dwh.v_fund_donor_transaction           -- dev 250844
UNION ALL SELECT 'v_fund_collection_by_product', COUNT(*) FROM dwh.v_fund_collection_by_product
UNION ALL SELECT 'v_fund_collection_target',   COUNT(*) FROM dwh.v_fund_collection_target           -- dev 16 (1 periode x 16 produk)
UNION ALL SELECT 'v_hc_batch_item',            COUNT(*) FROM dwh.v_hc_batch_item                    -- dev 807989
UNION ALL SELECT 'v_hc_passed_report',         COUNT(*) FROM dwh.v_hc_passed_report                 -- dev 349428 (350477 baris sumber; 1049 donor tak ada di fund.donor)
UNION ALL SELECT 'v_fund_marketer',            COUNT(*) FROM dwh.v_fund_marketer                    -- dev 0
UNION ALL SELECT 'v_fund_marketer_target (2026)', COUNT(*) FROM dwh.v_fund_marketer_target WHERE year = 2026;  -- dev 0

\echo '== 2. Tidak ada baris ganda per kunci (harus 0 baris) =='
SELECT donor_id, COUNT(*) FROM dwh.v_fund_donor GROUP BY donor_id HAVING COUNT(*) > 1;
SELECT transaction_item_id, COUNT(*) FROM dwh.v_fund_donor_transaction GROUP BY transaction_item_id HAVING COUNT(*) > 1;
SELECT batch_item_id, COUNT(*) FROM dwh.v_hc_batch_item GROUP BY batch_item_id HAVING COUNT(*) > 1;
SELECT report_id, COUNT(*) FROM dwh.v_hc_passed_report GROUP BY report_id HAVING COUNT(*) > 1;
SELECT period_id, product_id, COUNT(*) FROM dwh.v_fund_collection_target GROUP BY 1, 2 HAVING COUNT(*) > 1;

\echo '== 3. Donor default (tepat 1) dan cakupan label =='
SELECT COUNT(*) FILTER (WHERE is_default_donor) AS default_donor,
       COUNT(*) FILTER (WHERE donor_type_label IS NULL) AS no_type_label,
       COUNT(*) FILTER (WHERE donor_type = 'I') AS individual,
       COUNT(*) FILTER (WHERE donor_type = 'C') AS corporate
  FROM dwh.v_fund_donor;

\echo '== 4. B3: total per bulan authstatus T (amount mentah vs signed) =='
SELECT date_trunc('month', actual_date) AS month, COUNT(*) AS n, SUM(amount) AS amount_raw, SUM(signed_amount) AS amount_signed
  FROM dwh.v_fund_donor_transaction
 WHERE authstatus = 'T'
 GROUP BY 1 ORDER BY 1 DESC LIMIT 6;

\echo '== 5. B4: realisasi per tahun & produk (authstatus T) + target per periode =='
SELECT year, COUNT(DISTINCT product_id) AS products, SUM(signed_amount) AS realization
  FROM dwh.v_fund_collection_by_product WHERE authstatus = 'T' GROUP BY 1 ORDER BY 1;
SELECT period_year, COUNT(*) AS products, SUM(target_amount) AS total_target
  FROM dwh.v_fund_collection_target GROUP BY 1 ORDER BY 1;

\echo '== 6. B5/B6: batch HC terbaru — 4 daftar =='
WITH b AS (SELECT MAX(batch_id) AS batch_id FROM dwh.v_hc_batch_item)
SELECT (SELECT COUNT(*) FROM dwh.v_hc_batch_item i, b WHERE i.batch_id = b.batch_id) AS donation_rows,
       (SELECT COUNT(DISTINCT donor_no) FROM dwh.v_hc_batch_item i, b WHERE i.batch_id = b.batch_id AND i.is_create_employee_data = 'T') AS new_donors,
       (SELECT COUNT(DISTINCT donor_no) FROM dwh.v_hc_batch_item i, b WHERE i.batch_id = b.batch_id
         AND (i.amount_zakat < 0 OR i.amount_infaq < 0 OR i.amount_anak_asuh < 0 OR i.amount_anak_yatim < 0 OR i.amount_wakaf < 0 OR i.amount_qurban < 0)) AS resigned_donors,
       (SELECT COUNT(*) FROM dwh.v_hc_passed_report p, b WHERE p.batch_id = b.batch_id) AS not_yet_si;

\echo '== 7. Sampel (tanpa PII berlebih: hanya 3 baris) =='
SELECT donor_no, donor_type, donor_group_code, status_label, join_date, branch_code FROM dwh.v_fund_donor LIMIT 3;
SELECT batch_id, batch_period_desc, batch_date, amount_zakat, amount_infaq FROM dwh.v_hc_batch_item LIMIT 3;
SELECT batch_id, donor_no, commitment_zakat, commitment_infaq, commitment_wakaf FROM dwh.v_hc_passed_report WHERE commitment_zakat > 0 LIMIT 3;

\echo '== 8. EXPLAIN performa (bandingkan sebelum/sesudah index transaction/014_fund_reports_indexes.sql) =='
EXPLAIN (ANALYZE, BUFFERS)
SELECT donor_no, SUM(amount) FROM dwh.v_fund_donor_transaction
 WHERE authstatus = 'T' AND actual_date >= DATE '2026-03-01' AND actual_date < DATE '2026-04-01'
   AND branch_code = '001' AND NOT is_default_donor
 GROUP BY donor_no ORDER BY 2 DESC LIMIT 10;                                                                -- dev ~2,6 dtk sebelum index

EXPLAIN (ANALYZE, BUFFERS)
SELECT product_id, SUM(signed_amount) FROM dwh.v_fund_collection_by_product
 WHERE year = 2026 AND authstatus = 'T' GROUP BY product_id;                                                -- dev ~2,9 dtk sebelum index

EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM dwh.v_hc_passed_report WHERE batch_id = (SELECT MAX(batchid) FROM transaction.humancapitalbatch);  -- dev ~0,6 dtk

EXPLAIN (ANALYZE, BUFFERS)
SELECT donor_no, SUM(amount_zakat) FROM dwh.v_hc_batch_item
 WHERE batch_date >= DATE '2026-01-01' AND batch_date < DATE '2026-02-01' GROUP BY donor_no;               -- dev ~0,1 dtk

EXPLAIN (ANALYZE, BUFFERS)
SELECT * FROM dwh.v_fund_marketer_target WHERE year = 2026;                                                 -- planner harus mendorong year ke subquery
