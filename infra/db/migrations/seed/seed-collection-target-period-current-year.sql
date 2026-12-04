-- Seed OPSIONAL: periode target penghimpunan tahun berjalan — portal ZAKAT (mziss_laz / mziss_laz_dev).
-- Grup FUND-009 (keputusan #1: legacy tidak bisa membuat periode dari UI). JANGAN apply ke wakaf.
-- Prasyarat: fund/V002__colltarget_sequence_unique.sql sudah diterapkan.
--
-- Membuat satu baris fund.colltargetperiod untuk tahun berjalan bila belum ada
-- (periodid = MAX+1 karena tabel tanpa sequence; periode_code = tahun 4 digit, mengikuti
-- data yang ada: periodvalue=2013, periode_code='2013', periodamount=0).
-- Baris colltarget per produk TIDAK dibuat: detail API memakai LEFT JOIN (NULL → 0) dan
-- dispatcher meng-INSERT saat target pertama kali disetujui.
-- Idempoten. Untuk tahun lain, ubah nilai tahun di CTE.

BEGIN;

LOCK TABLE fund.colltargetperiod IN SHARE ROW EXCLUSIVE MODE;

INSERT INTO fund.colltargetperiod (periodid, periodvalue, periode_code, periodamount)
SELECT
  COALESCE((SELECT MAX(periodid) FROM fund.colltargetperiod), 0) + 1,
  CAST(EXTRACT(YEAR FROM CURRENT_DATE) AS INTEGER),
  CAST(CAST(EXTRACT(YEAR FROM CURRENT_DATE) AS INTEGER) AS VARCHAR),
  0
WHERE NOT EXISTS (
  SELECT 1 FROM fund.colltargetperiod
  WHERE periodvalue = CAST(EXTRACT(YEAR FROM CURRENT_DATE) AS INTEGER)
);

COMMIT;

-- Verifikasi:
-- SELECT periodid, periodvalue, periode_code, periodamount FROM fund.colltargetperiod ORDER BY periode_code;
