-- [DASHBOARD-PENGHIMPUNAN] Ringkasan harian penghimpunan: dwh.agg_collection_daily
--
-- Grain: (actual_date, branch_code, fund_entity) dari dwh.v_collection (authstatus='T', D3).
-- Hanya hari SEBELUM cutoff_date (= CURRENT_DATE saat refresh); hari ini dibaca live dari v_collection
-- oleh report-api (query hybrid). Refresh = rebuild penuh dalam satu transaksi (MVCC → pembaca
-- selalu melihat snapshot lama ATAU baru, tidak pernah setengah). Dipanggil periodik oleh api-python
-- (modul dwh_refresh, di bawah pg_try_advisory_lock). Portal ZAKAT saja (wakaf tidak punya fundraising).
--
-- NULL branch_code/fund_entity (kolom sumber nullable) dipetakan ke '' / 0 agar nominal tidak hilang
-- dan total tetap = v_collection (query live di report-api memakai COALESCE yang sama).
--
-- Idempotent: aman dijalankan berulang. Bila filter authstatus pada v_collection berubah (K4),
-- ubah fungsi ini DAN query live di report-api/fundraising/dashboard/service.py.
--
-- Apply (dev): psql "$DATABASE_URL_ZAKAT" -f infra/db/migrations/dwh/agg_collection_daily.sql
-- Role yang menjalankan job refresh harus pemilik/berhak INSERT/DELETE tabel ini;
-- role report-api cukup SELECT.

CREATE SCHEMA IF NOT EXISTS dwh;

CREATE TABLE IF NOT EXISTS dwh.agg_collection_daily (
    actual_date  DATE           NOT NULL,
    branch_code  VARCHAR(5)     NOT NULL,
    fund_entity  INTEGER        NOT NULL,
    amount       NUMERIC(20, 2) NOT NULL,
    PRIMARY KEY (actual_date, branch_code, fund_entity)
);

CREATE TABLE IF NOT EXISTS dwh.agg_collection_daily_meta (
    id           SMALLINT    PRIMARY KEY CHECK (id = 1),
    cutoff_date  DATE        NOT NULL,
    refreshed_at TIMESTAMPTZ NOT NULL,
    row_count    INTEGER,
    duration_ms  INTEGER
);

CREATE OR REPLACE FUNCTION dwh.refresh_agg_collection_daily()
RETURNS INTEGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_started TIMESTAMPTZ := clock_timestamp();
    v_cutoff  DATE        := CURRENT_DATE;
    v_rows    INTEGER;
BEGIN
    DELETE FROM dwh.agg_collection_daily;

    INSERT INTO dwh.agg_collection_daily (actual_date, branch_code, fund_entity, amount)
    SELECT CAST(c.actualdate AS DATE),
           COALESCE(c.branch_code, ''),
           COALESCE(c.fund_entity, 0),
           CAST(SUM(CAST(c.amount AS NUMERIC)) AS NUMERIC(20, 2))
    FROM dwh.v_collection c
    WHERE c.authstatus = 'T'
      AND c.actualdate < v_cutoff
    GROUP BY CAST(c.actualdate AS DATE), COALESCE(c.branch_code, ''), COALESCE(c.fund_entity, 0);

    GET DIAGNOSTICS v_rows = ROW_COUNT;

    INSERT INTO dwh.agg_collection_daily_meta (id, cutoff_date, refreshed_at, row_count, duration_ms)
    VALUES (1, v_cutoff, now(), v_rows,
            CAST(EXTRACT(EPOCH FROM (clock_timestamp() - v_started)) * 1000 AS INTEGER))
    ON CONFLICT (id) DO UPDATE
       SET cutoff_date  = EXCLUDED.cutoff_date,
           refreshed_at = EXCLUDED.refreshed_at,
           row_count    = EXCLUDED.row_count,
           duration_ms  = EXCLUDED.duration_ms;

    RETURN v_rows;
END;
$$;

-- Initial load (idempotent: rebuild penuh).
SELECT dwh.refresh_agg_collection_daily();
