-- APPLY TO: mziss_laz (portal zakat; aman juga di mziss_wakaf) — idempoten, aman dijalankan ulang
-- MIGRATION: index parsial untuk cek "hold" anggaran (branch fix/budget-delete-hold)
--
-- api-python (finance/budget/service.py) mencari submission tertunda per budget:
--   WHERE entity_type IN ('budget_update','budget_delete')
--     AND status IN ('PENDING','PROCESSING')
--     AND payload->>'budget_id' = <id>
-- dipakai saat revisi nominal, submit edit/hapus, dan kolom `on_hold` di list Revisi Anggaran
-- (EXISTS per baris). Index parsial → kecil (hanya submission anggaran yang tertunda).
-- Kode berjalan benar TANPA index ini (hanya lebih lambat); jalankan kapan saja.

CREATE INDEX IF NOT EXISTS idx_otorisasi_submission_budget_hold
    ON otorisasi.submission ((payload->>'budget_id'))
    WHERE entity_type IN ('budget_update', 'budget_delete')
      AND status IN ('PENDING', 'PROCESSING');
