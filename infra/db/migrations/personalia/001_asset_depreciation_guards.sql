-- Migration Guard: Anti double-depreciation per aset & periode
-- Portal: zakat (mziss_laz / mziss_laz_dev) — JANGAN apply ke mziss_wakaf.
-- Prasyarat sebelum apply: pastikan query duplikat (deprassetid, CAST(deprperiode AS DATE))
--   WHERE assettransitemtype = 'D' menghasilkan 0 baris.

CREATE UNIQUE INDEX IF NOT EXISTS uq_asset_tx_item_depr_period
  ON personalia.assettransactionitem (deprassetid, CAST(deprperiode AS DATE))
  WHERE assettransitemtype = 'D';
