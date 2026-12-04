-- [DASHBOARD] View dashboard per cabang (L-g/L-k, A11)
-- Portal: zakat (mziss_laz / mziss_laz_dev) DAN wakaf (mziss_wakaf) — portal-neutral.
--   Wakaf (2026-12-04, read-only): definisi 4 view legacy dashboard.* di mziss_wakaf IDENTIK dengan
--   zakat; parity (1)–(3) = 0 baris selisih, (4) = SUM budget per periode. Tidak perlu file wakaf terpisah.
--   Apply wakaf: psql "<DSN mziss_wakaf>" -f infra/db/migrations/dwh/v_dashboard_branch.sql
-- Tanggal: 2026-12-04
-- Specs: docs/todos/2026-12-04-005-dashboard-consolidation/specs.md §3.3
--
-- Pengganti cabang-aware untuk view legacy dashboard.* (TIDAK diubah, tetap ada):
--   dwh.v_dashboard_fund_monthly   <- dashboard.v_fund_monthyear_bycash   (accounttitype='D')
--   dwh.v_dashboard_dist_monthly   <- dashboard.v_dist_monthyear_byproduct (accounttitype='Z')
--   dwh.v_dashboard_ashnaf_monthly <- dashboard.v_ashnaf_bymonthyear
--   dwh.v_dashboard_budget_yearly  <- dashboard.v_budget_bymonthyear (lihat catatan BUDGET)
--
-- Perbedaan dari legacy:
--   * Kolom branch_code (transactionitem.branchcode; budget: transaction.budget.branchcode).
--   * Tanpa row_number() OVER (...) — window function di legacy menghalangi predicate
--     pushdown sehingga filter tahun/bulan dievaluasi SETELAH agregasi seluruh histori.
--   * Tahun/bulan INTEGER (tidak perlu CAST di report-api).
--   * LEFT JOIN channel (ch) legacy dihapus: tidak dipakai di SELECT/GROUP BY baru,
--     dan LEFT JOIN tidak memfilter baris. JOIN lain (donor, productaccount, branch, ...)
--     dipertahankan persis agar total identik.
--   * BUDGET: legacy mengulang nilai anggaran TAHUNAN pada setiap baris bulan (budget_amount
--     ter-SUM 12x di dashboard) dan realisasi hanya cocok bila bulan transaksi = periodvalue
--     anak (2026: realisasi NULL). View baru ber-grain tahun: anggaran = SUM(budget.amount)
--     periode tahun; realisasi = SUM budgettransaction atas anggaran tsb (R = pengurang).
--     Parity budget dengan legacy TIDAK berlaku (legacy salah) — bandingkan dengan query (4).
--
-- Apply (JANGAN otomatis; kredensial dari infra/.env):
--   psql "$DATABASE_URL_ZAKAT" -f infra/db/migrations/dwh/v_dashboard_branch.sql
--
-- Verifikasi parity (harus 0 baris selisih):
--   (1) SELECT y, m, SUM(fund_amount) FROM (
--         SELECT fund_year y, fund_month m, fund_amount FROM dwh.v_dashboard_fund_monthly
--         UNION ALL
--         SELECT CAST(fund_year AS INTEGER), CAST(fund_month AS INTEGER), -fund_amount
--         FROM dashboard.v_fund_monthyear_bycash) x
--       GROUP BY 1, 2 HAVING ABS(SUM(fund_amount)) > 0.01;
--   (2) sama untuk dist (dist_amount) vs dashboard.v_dist_monthyear_byproduct
--   (3) sama untuk ashnaf (count_ashnaf per ashnaf_name) vs dashboard.v_ashnaf_bymonthyear
--   (4) SELECT budget_year, SUM(budget_amount), SUM(budget_realization)
--       FROM dwh.v_dashboard_budget_yearly GROUP BY 1 ORDER BY 1 DESC;
--       vs SELECT bp.periodvalue, SUM(bd.amount) FROM transaction.budget bd
--          JOIN transaction.budgetperiod bp ON bp.periodid = bd.periodid GROUP BY 1;
-- Performa (contoh 1 cabang x 6 bulan):
--   EXPLAIN ANALYZE SELECT fund_year, fund_month, SUM(fund_amount)
--   FROM dwh.v_dashboard_fund_monthly
--   WHERE branch_code = '001' AND (fund_year * 12 + fund_month) BETWEEN 2026*12+5 AND 2026*12+10
--   GROUP BY 1, 2;

CREATE SCHEMA IF NOT EXISTS dwh;

-- ── Penghimpunan per cabang × bulan ──────────────────────────────────────────
CREATE OR REPLACE VIEW dwh.v_dashboard_fund_monthly AS
SELECT
    CAST(i.branchcode AS VARCHAR(20))                      AS branch_code,
    CAST(date_part('year', t.actualdate) AS INTEGER)       AS fund_year,
    CAST(date_part('month', t.actualdate) AS INTEGER)      AS fund_month,
    SUM(CASE WHEN CAST(i.mutationtype AS TEXT) = 'C' THEN i.amount
             ELSE CAST(-1 AS NUMERIC) * i.amount END)      AS fund_amount
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i ON a.transactionitemid = i.transactionitemid
JOIN transaction.financialaccount f ON CAST(a.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.productaccount p ON CAST(p.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.donor d ON a.donorid = d.donorid
JOIN transaction.branch b ON CAST(b.branchcode AS TEXT) = CAST(i.branchcode AS TEXT)
JOIN transaction.transaction t ON i.transactionid = t.transactionid
WHERE CAST(i.currencycode AS TEXT) = 'IDR'
  AND CAST(a.accounttitype AS TEXT) = 'D'
GROUP BY i.branchcode, date_part('year', t.actualdate), date_part('month', t.actualdate);

-- ── Penyaluran per cabang × bulan ────────────────────────────────────────────
CREATE OR REPLACE VIEW dwh.v_dashboard_dist_monthly AS
SELECT
    CAST(i.branchcode AS VARCHAR(20))                      AS branch_code,
    CAST(date_part('year', t.actualdate) AS INTEGER)       AS dist_year,
    CAST(date_part('month', t.actualdate) AS INTEGER)      AS dist_month,
    SUM(CASE WHEN CAST(i.mutationtype AS TEXT) = 'D' THEN i.amount
             ELSE CAST(-1 AS NUMERIC) * i.amount END)      AS dist_amount
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i ON a.transactionitemid = i.transactionitemid
JOIN transaction.financialaccount f ON CAST(a.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.productaccount pa ON CAST(pa.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.product p1 ON p1.productid = pa.productid
JOIN transaction.product p2 ON p2.productid = p1.parentproductid
JOIN transaction.branch b ON CAST(b.branchcode AS TEXT) = CAST(i.branchcode AS TEXT)
JOIN transaction.transaction t ON i.transactionid = t.transactionid
WHERE CAST(i.currencycode AS TEXT) = 'IDR'
  AND CAST(a.accounttitype AS TEXT) = 'Z'
GROUP BY i.branchcode, date_part('year', t.actualdate), date_part('month', t.actualdate);

-- ── Asnaf per cabang × bulan ─────────────────────────────────────────────────
CREATE OR REPLACE VIEW dwh.v_dashboard_ashnaf_monthly AS
SELECT
    CAST(i.branchcode AS VARCHAR(20))                      AS branch_code,
    CAST(date_part('year', t.actualdate) AS INTEGER)       AS realization_year,
    CAST(date_part('month', t.actualdate) AS INTEGER)      AS realization_month,
    a.ashnaf                                               AS ashnaf_code,
    ea.enum_description                                    AS ashnaf_name,
    CAST(COUNT(a.ashnaf) AS INTEGER)                       AS count_ashnaf
FROM transaction.accounttransactionitem a
JOIN transaction.transactionitem i ON a.transactionitemid = i.transactionitemid
JOIN transaction.transaction t ON i.transactionid = t.transactionid
JOIN transaction.financialaccount f ON CAST(a.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.productaccount p ON CAST(p.accountno AS TEXT) = CAST(f.accountno AS TEXT)
JOIN transaction.product pr ON p.productid = pr.productid
JOIN transaction.product gpr ON pr.parentproductid = gpr.productid
JOIN transaction.branch b ON CAST(b.branchcode AS TEXT) = CAST(i.branchcode AS TEXT)
JOIN transaction.enum_varchar ea
  ON CAST(ea.enum_value AS TEXT) = CAST(a.ashnaf AS TEXT)
 AND CAST(ea.enum_name AS TEXT) = 'eAshnaf'
WHERE CAST(a.accounttitype AS TEXT) = 'Z'
  AND CAST(i.currencycode AS TEXT) = 'IDR'
GROUP BY i.branchcode, date_part('year', t.actualdate), date_part('month', t.actualdate),
         a.ashnaf, ea.enum_description;

-- ── Anggaran per cabang × tahun × owner ──────────────────────────────────────
CREATE OR REPLACE VIEW dwh.v_dashboard_budget_yearly AS
WITH budget_year AS (
    SELECT
        bd.budgetid,
        bd.ownerid,
        CAST(COALESCE(bd.branchcode, '') AS VARCHAR(20))   AS branch_code,
        CAST(bp.periodvalue AS INTEGER)                    AS budget_year,
        bd.amount
    FROM transaction.budget bd
    JOIN transaction.budgetperiod bp ON bp.periodid = bd.periodid
    WHERE bp.parentperiodid IS NULL
),
realization AS (
    SELECT
        bt.budgetid,
        SUM(CASE WHEN CAST(bt.budgettranstype AS TEXT) = 'R'
                 THEN CAST(-1 AS DOUBLE PRECISION) * ti.ekuivalenamount
                 ELSE ti.ekuivalenamount END)              AS realization
    FROM transaction.budgettransaction bt
    JOIN transaction.transactionitem ti ON ti.transactionitemid = bt.transactionitemid
    JOIN transaction.transaction t ON t.transactionid = ti.transactionid
    GROUP BY bt.budgetid
)
SELECT
    y.branch_code,
    y.budget_year,
    y.ownerid                                              AS owner_id,
    bo.ownername                                           AS owner_name,
    SUM(y.amount)                                          AS budget_amount,
    SUM(COALESCE(r.realization, 0))                        AS budget_realization
FROM budget_year y
JOIN transaction.budgetowner bo ON bo.ownerid = y.ownerid
LEFT JOIN realization r ON r.budgetid = y.budgetid
GROUP BY y.branch_code, y.budget_year, y.ownerid, bo.ownername;
