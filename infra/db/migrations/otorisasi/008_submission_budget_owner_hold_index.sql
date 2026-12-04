-- APPLY TO: mziss_wakaf (aman juga di mziss_laz) — idempoten, aman dijalankan ulang
-- MIGRATION: index parsial untuk cek "hold" pemilik anggaran (maker-checker budget_owner wakaf)
--
-- api-python (finance/master/parameter/service.py) mencari submission budget_owner tertunda:
--   WHERE entity_type = 'budget_owner'
--     AND status IN ('PENDING','PROCESSING')
--     AND (payload->>'owner_id' = <id>  ATAU  upper(payload->>'owner_code') = upper(<kode>))
-- dipakai untuk menolak submit ganda pada pemilik yang sama dan duplikasi kode.
-- Index parsial → kecil (hanya submission budget_owner yang tertunda).
-- Kode berjalan benar TANPA index ini (hanya lebih lambat); jalankan kapan saja.
--
-- ROLLBACK:
--   DROP INDEX IF EXISTS otorisasi.idx_otorisasi_submission_budget_owner_id;
--   DROP INDEX IF EXISTS otorisasi.idx_otorisasi_submission_budget_owner_code;

CREATE INDEX IF NOT EXISTS idx_otorisasi_submission_budget_owner_id
    ON otorisasi.submission ((payload->>'owner_id'))
    WHERE entity_type = 'budget_owner'
      AND status IN ('PENDING', 'PROCESSING');

CREATE INDEX IF NOT EXISTS idx_otorisasi_submission_budget_owner_code
    ON otorisasi.submission ((upper(payload->>'owner_code')))
    WHERE entity_type = 'budget_owner'
      AND status IN ('PENDING', 'PROCESSING');
