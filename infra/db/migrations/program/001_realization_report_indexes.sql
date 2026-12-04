-- [PERF][L5] Index pendukung laporan realisasi (dwh.v_report_realization_regular)
-- Portal: zakat (mziss_laz); aman juga untuk wakaf bila skema program ada.
-- Tanggal: 2026-12-04
--
-- Tabel program.* hanya punya PK; FK join berikut tanpa index sehingga setiap join jatuh ke
-- Seq Scan. Tabel kecil (<40 rb baris; build terukur 10-30 ms per index dalam transaksi
-- rollback), tetapi index ini mencegah degradasi saat data tumbuh.
-- Dampak: tambahan terhadap perbaikan view (dwh/v_report_realization_regular_perf.sql);
--   count 2013-2016 ~34 ms -> ~60 ms total eksekusi sama-sama di bawah 0,1 s (tidak signifikan
--   saat ini; manfaat utama ke depan).
--
-- Urutan apply: boleh sebelum/sesudah file view. CREATE INDEX CONCURRENTLY TIDAK boleh di
--   dalam transaksi: jalankan tanpa --single-transaction, satu statement per eksekusi psql.
-- Apply: psql -h localhost -U transaction -d mziss_laz -f infra/db/migrations/program/001_realization_report_indexes.sql
--   (kredensial dari infra/.env; JANGAN dijalankan otomatis)
-- Rollback: DROP INDEX CONCURRENTLY IF EXISTS program.idx_realizationdetail_mustahiqproductid; (dst.)

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_realizationdetail_mustahiqproductid
  ON program.realizationdetail (mustahiqproductid);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_realizationdetail_realizationid
  ON program.realizationdetail (realizationid);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_realizationbudget_realizationid
  ON program.realizationbudget (realizationid);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_mustahiqproduct_productid
  ON program.mustahiqproduct (productid);
