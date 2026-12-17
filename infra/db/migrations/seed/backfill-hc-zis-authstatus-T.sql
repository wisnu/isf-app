-- Backfill K4: transaksi upload HC-ZIS (SD002) & ZIS Multi Bank (SDMULTI) yang terlanjur
-- tersimpan authstatus='A' harus 'T' (terotorisasi) agar masuk laporan/dashboard
-- (semua laporan memfilter transaction.authstatus='T').
--
-- Portal: zakat. DB: mziss_laz[_dev]. TIDAK dijalankan otomatis.
-- JALANKAN MANUAL setelah user setuju. Idempoten (baris 'A' habis -> 0 update).
-- Dev saat ini: 0 baris authstatus='A'. Header batch (batchupload/batchuploaditem) TIDAK disentuh.
--
-- Langkah:
--   1) Jalankan SELECT hitung (bagian 1) dan cocokkan angkanya dengan harapan.
--   2) Jalankan UPDATE (bagian 2) di dalam transaksi; cek hasil sebelum COMMIT.

-- 1) Hitung dulu (read-only)
SELECT transactioncode, COUNT(*) AS rows_to_fix, COALESCE(SUM(amount), 0) AS total_amount
FROM transaction.transaction
WHERE authstatus = 'A'
  AND transactioncode IN ('SD002', 'SDMULTI')
  AND batchid IS NOT NULL
  AND isposted = 'T'
GROUP BY transactioncode;

-- 2) Update
BEGIN;

UPDATE transaction.transaction
SET authstatus = 'T'
WHERE authstatus = 'A'
  AND transactioncode IN ('SD002', 'SDMULTI')
  AND batchid IS NOT NULL
  AND isposted = 'T';

-- Verifikasi: harus 0 baris
SELECT COUNT(*) AS sisa_A
FROM transaction.transaction
WHERE authstatus = 'A' AND transactioncode IN ('SD002', 'SDMULTI') AND batchid IS NOT NULL AND isposted = 'T';

COMMIT;  -- ganti ROLLBACK bila angka tidak sesuai
