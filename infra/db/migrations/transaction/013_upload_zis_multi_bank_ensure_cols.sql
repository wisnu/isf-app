-- 013_upload_zis_multi_bank_ensure_cols.sql
-- Portal: zakat (mziss_laz)
-- Fitur: Upload ZIS Multi Bank (fFundCollectionUploadMulti)
-- Memastikan kolom legacy batchupload & batchuploaditem tersedia (idempotent)

ALTER TABLE transaction.batchuploaditem
  ADD COLUMN IF NOT EXISTS amountzakatperusahaan NUMERIC(30, 6) DEFAULT 0,
  ADD COLUMN IF NOT EXISTS amountinfaqterikat     NUMERIC(30, 6) DEFAULT 0,
  ADD COLUMN IF NOT EXISTS amounttitipanqurban    NUMERIC(30, 6) DEFAULT 0;

ALTER TABLE transaction.batchupload
  ADD COLUMN IF NOT EXISTS authstatus VARCHAR(1) DEFAULT 'P';

CREATE INDEX IF NOT EXISTS idx_batchupload_type_date
  ON transaction.batchupload (batchuploadtype, uploaddate);
