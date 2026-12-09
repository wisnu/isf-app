-- [TUTUP-BUKU] Riwayat & progres Tutup Buku / BackDate (api-python finance/closing). Idempoten.
-- Spec: docs/todos/2026-12-09-001-tutup-buku-backdate/specs.md §Database.
-- Progres chunk ditulis atomik di transaksi yang sama dengan dailybalance (DB bisnis), sehingga
-- approve ulang setelah gagal = lanjut dari hari aktif kini (resume), bukan ulang dari awal.
-- Apply (dev saja, setelah review): psql "$DATABASE_URL_ZAKAT" -f 015_accounting_close_run.sql
--   (cek dulu SELECT current_database() = mziss_laz_dev). Pemilik: user aplikasi `transaction`.

CREATE TABLE IF NOT EXISTS transaction.accounting_close_run (
    id              BIGSERIAL    PRIMARY KEY,
    run_token       UUID         NOT NULL,
    action          VARCHAR(10)  NOT NULL,
    submission_id   INTEGER      NULL,
    from_date       DATE         NOT NULL,
    process_date    DATE         NOT NULL,
    last_done_date  DATE         NULL,
    chunks_total    INTEGER      NULL,
    chunks_done     INTEGER      NOT NULL DEFAULT 0,
    status          VARCHAR(10)  NOT NULL,
    error           VARCHAR(500) NULL,
    notes           VARCHAR(200) NULL,
    inputer_id      VARCHAR(30)  NOT NULL,
    approver_id     VARCHAR(30)  NULL,
    started_at      TIMESTAMP    NOT NULL DEFAULT NOW(),
    heartbeat_at    TIMESTAMP    NULL,
    finished_at     TIMESTAMP    NULL,
    CONSTRAINT uq_accounting_close_run_token UNIQUE (run_token),
    CONSTRAINT ck_accounting_close_run_action CHECK (action IN ('CLOSE', 'BACKDATE')),
    CONSTRAINT ck_accounting_close_run_status CHECK (status IN ('RUNNING', 'DONE', 'FAILED'))
);

CREATE INDEX IF NOT EXISTS idx_accounting_close_run_started
    ON transaction.accounting_close_run (started_at DESC);
CREATE INDEX IF NOT EXISTS idx_accounting_close_run_submission
    ON transaction.accounting_close_run (submission_id);

COMMENT ON TABLE transaction.accounting_close_run IS
    'Riwayat & progres Tutup Buku (CLOSE) / BackDate (BACKDATE) dari isf-app (finance/closing).';
