-- Migration: personalia/004_inventoryunit_status_default.sql
-- Portal: zakat (mziss_laz / mziss_laz_dev) — JANGAN apply ke mziss_wakaf.
-- Dibuat: 2026-12-06 — Grup 3 Inventaris ATK (generalaffair), tindak lanjut specs §4.1
--
-- Isi:
--   1. Backfill personalia.inventoryunit.status NULL → 'A' (31 baris di dev). Aplikasi baru
--      sudah memperlakukan NULL sebagai aktif (COALESCE(status,'A')), jadi tidak ada perubahan
--      perilaku — hanya merapikan data.
--   2. DEFAULT 'A' untuk insert berikutnya. TIDAK menambah NOT NULL agar insert dari aplikasi
--      legacy yang mungkin masih berjalan berdampingan tidak gagal.
--
-- Sengaja TIDAK dibuat (keputusan 2026-12-06, lihat README §7):
--   UNIQUE (invunitcode) / UNIQUE (invcode). Data legacy memakai kode sebagai kode kategori
--   (11 satuan 'PCS' dengan nama berbeda; 'BLPN' untuk 4 jenis bolpoin, 'KRTS' untuk 5 jenis
--   kertas) dan sebagian sudah dipakai transaksi. Duplikat dicegah di api-python pada level
--   kombinasi kode + nama (case/trim-insensitive) di bawah advisory lock.
--
-- Idempoten: aman dijalankan ulang.
--
-- Rollback (manual):
--   ALTER TABLE personalia.inventoryunit ALTER COLUMN status DROP DEFAULT;
--   (backfill NULL → 'A' tidak perlu dibalik: NULL dan 'A' bermakna sama di aplikasi.)

BEGIN;

UPDATE personalia.inventoryunit
   SET status = 'A'
 WHERE status IS NULL;

ALTER TABLE personalia.inventoryunit ALTER COLUMN status SET DEFAULT 'A';

COMMIT;

-- Verifikasi:
-- SELECT status, COUNT(*) FROM personalia.inventoryunit GROUP BY 1;   -- tidak ada NULL
-- SELECT column_default FROM information_schema.columns
--  WHERE table_schema = 'personalia' AND table_name = 'inventoryunit' AND column_name = 'status';
