-- =====================================================================================
-- 017_backfill_journalitem_accountinstance.sql   (portal ZAKAT — mziss_laz / mziss_laz_dev)
-- Tutup Buku & BackDate — Prasyarat P1-b (specs.md §"Backfill (P1-b)")
--
-- Memperbaiki journalitem lama yang ditulis isf-app SEBELUM P1 (fl_account = nomor rekening,
-- accountinstance_id / nilai_kurs NULL) agar identik dengan format legacy:
--   fl_account = kode GL, subaccountcode = nomor rekening, accountinstance_id terisi,
--   nilai_kurs = 1 (IDR), kode_kurs = 'BOOKING'.
--
-- JANGAN dijalankan otomatis / oleh builder. Dijalankan MANUAL oleh operator setelah kode P1 rilis:
--   1. Jalankan Bagian 0 + A (dry-run, SELECT saja; temp view hanya untuk sesi ini) → lampirkan hasil ke tiket.
--   2. Bila A2 menunjukkan baris terdampak pada/ sebelum hari tutup buku terakhir → STOP, butuh keputusan
--      user (BackDate ke min(journal_date) lalu Tutup Buku ulang). Backfill tidak mengubah dailybalance.
--   3. Jalankan Bagian B (BEGIN … COMMIT). Idempoten: semua UPDATE ber-`WHERE accountinstance_id IS NULL`
--      atau `nilai_kurs IS NULL` → aman di-rerun.
--   4. Jalankan Bagian C (verifikasi).
--
-- Kondisi dev 2026-12-09: 0 baris terdampak (semua jurnal 2026 berasal dari legacy).
-- Pemetaan GL = legacy (FinancialAccount.py): kas/bank → cashaccount.accountinterface;
-- penghimpunan → glinterface(productid, PHP_ZAKAT/INFAQ/WAKAF/NONHALAL per fundentity 1/2/3/5).
-- Baris yang tidak bisa dipastikan (UNRESOLVED) TIDAK diubah → dikoreksi manual; precheck Tutup Buku
-- tetap menolak selama masih ada.
-- =====================================================================================


-- -------------------------------------------------------------------------------------
-- Bagian 0 — klasifikasi (TEMP VIEW, hanya hidup di sesi ini; tidak mengubah data)
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE TEMP VIEW tmp_ji_backfill_class AS
WITH affected AS (
    SELECT ji.fl_journal, ji.journalitem_no, ji.fl_account, ji.branch_code,
           COALESCE(NULLIF(TRIM(ji.valuta_code), ''), 'IDR') AS valuta_code,
           ji.source_key_id, ji.accountinstance_id, ji.nilai_kurs,
           CAST(j.journal_date AS DATE) AS journal_date
    FROM transaction.journalitem ji
    JOIN transaction.journal j ON j.journal_no = ji.fl_journal
    WHERE ji.accountinstance_id IS NULL OR ji.nilai_kurs IS NULL
),
target AS (
    SELECT a.*,
           -- GL_OK: fl_account sudah akun GL detail
           (SELECT acc.account_code FROM transaction.account acc
             WHERE acc.account_code = a.fl_account AND acc.is_detail = 'T') AS gl_direct,
           -- CASH: fl_account = rekening kas/bank → accountinterface
           (SELECT NULLIF(TRIM(ca.accountinterface), '') FROM transaction.cashaccount ca
             WHERE ca.accountno = a.fl_account) AS gl_cash,
           -- COLLECTION: fl_account = rekening produk + item penghimpunan (ATI 'D') → glinterface PHP_*
           (SELECT NULLIF(TRIM(g.accountcode), '')
              FROM transaction.accounttransactionitem ati
              JOIN transaction.productaccount pa ON pa.accountno = ati.accountno
              JOIN transaction.glinterface g
                ON g.productid = pa.productid
               AND g.interfacecode = CASE ati.fundentity
                                       WHEN 1 THEN 'PHP_ZAKAT' WHEN 2 THEN 'PHP_INFAQ'
                                       WHEN 3 THEN 'PHP_WAKAF' WHEN 5 THEN 'PHP_NONHALAL' END
             WHERE ati.transactionitemid = a.source_key_id
               AND ati.accounttitype = 'D'
               AND ati.accountno = a.fl_account
             ORDER BY g.interfaceid
             LIMIT 1) AS gl_collection
    FROM affected a
),
classified AS (
    SELECT t.*,
           CASE
             WHEN t.gl_direct IS NOT NULL THEN 'GL_OK'
             WHEN t.gl_cash IS NOT NULL THEN 'CASH'
             WHEN t.gl_collection IS NOT NULL THEN 'COLLECTION'
             ELSE 'UNRESOLVED'
           END AS category,
           COALESCE(t.gl_direct, t.gl_cash, t.gl_collection) AS gl_target
    FROM target t
)
SELECT c.*,
       (SELECT ai.accountinstance_id FROM transaction.accountinstance ai
         WHERE ai.account_code = c.gl_target
           AND ai.branch_code = c.branch_code
           AND ai.currency_code = c.valuta_code
         ORDER BY ai.accountinstance_id
         LIMIT 1) AS instance_target
FROM classified c;


-- -------------------------------------------------------------------------------------
-- Bagian A — DRY RUN (SELECT saja)
-- -------------------------------------------------------------------------------------

-- A1. Baris terdampak per kategori. "tanpa_instance" > 0 pada kategori yang bisa dipetakan =
--     accountinstance (gl, cabang, valuta) belum ada → buat dulu lewat master (tidak dibuat otomatis).
SELECT category,
       COUNT(*)                                                        AS rows_affected,
       COUNT(*) FILTER (WHERE instance_target IS NULL)                 AS without_instance,
       COUNT(*) FILTER (WHERE accountinstance_id IS NULL)              AS instance_null,
       COUNT(*) FILTER (WHERE nilai_kurs IS NULL)                      AS nilai_kurs_null,
       MIN(journal_date)                                               AS min_journal_date,
       MAX(journal_date)                                               AS max_journal_date
FROM tmp_ji_backfill_class
GROUP BY category
ORDER BY category;

-- A2. Tanggal jurnal terdampak vs hari tutup buku terakhir (hari aktif − 1).
--     affected_on_closed_days > 0 → dailybalance hari-hari itu TIDAK memuat jurnal ini:
--     perlu BackDate ke min_journal_date lalu Tutup Buku ulang (keputusan user, bukan otomatis).
WITH last_closed AS (
    SELECT CAST(MIN(datevalue) AS DATE) - 1 AS last_closed_date
    FROM transaction.accountingday
    WHERE periode_status = 'A'
)
SELECT lc.last_closed_date,
       MIN(c.journal_date)                                               AS min_journal_date,
       COUNT(*) FILTER (WHERE c.journal_date <= lc.last_closed_date)     AS affected_on_closed_days
FROM last_closed lc
LEFT JOIN tmp_ji_backfill_class c ON TRUE
GROUP BY lc.last_closed_date;

-- A3. Daftar baris UNRESOLVED / tanpa instance (ekspor untuk koreksi manual).
SELECT fl_journal, journalitem_no, fl_account, branch_code, valuta_code, journal_date,
       category, gl_target
FROM tmp_ji_backfill_class
WHERE category = 'UNRESOLVED' OR instance_target IS NULL
ORDER BY journal_date, fl_journal, journalitem_no;

-- A4. (Info) jurnal tanpa kolom periode (ditulis isf-app sebelum P1). Tidak diubah oleh skrip ini.
SELECT COUNT(*) AS journals_without_period
FROM transaction.journal j
WHERE (j.periode_code IS NULL OR j.fl_accountingperiode IS NULL OR j.fl_accountingyear IS NULL)
  AND EXISTS (SELECT 1 FROM tmp_ji_backfill_class c WHERE c.fl_journal = j.journal_no);


-- -------------------------------------------------------------------------------------
-- Bagian B — UPDATE idempoten (jalankan HANYA setelah hasil Bagian A ditinjau)
-- -------------------------------------------------------------------------------------
BEGIN;

-- B1. GL_OK: fl_account sudah GL detail → isi accountinstance_id saja.
UPDATE transaction.journalitem ji
SET accountinstance_id = c.instance_target
FROM tmp_ji_backfill_class c
WHERE c.category = 'GL_OK'
  AND c.instance_target IS NOT NULL
  AND ji.fl_journal = c.fl_journal
  AND ji.journalitem_no = c.journalitem_no
  AND ji.accountinstance_id IS NULL;

-- B2. CASH / COLLECTION: nomor rekening dipindah ke subaccountcode, fl_account = GL, isi instance.
UPDATE transaction.journalitem ji
SET subaccountcode     = COALESCE(ji.subaccountcode, ji.fl_account),
    fl_account         = c.gl_target,
    accountinstance_id = c.instance_target
FROM tmp_ji_backfill_class c
WHERE c.category IN ('CASH', 'COLLECTION')
  AND c.instance_target IS NOT NULL
  AND ji.fl_journal = c.fl_journal
  AND ji.journalitem_no = c.journalitem_no
  AND ji.accountinstance_id IS NULL;

-- B3. Semua baris IDR: nilai_kurs = 1, kode_kurs = 'BOOKING' (hanya yang masih kosong).
UPDATE transaction.journalitem ji
SET nilai_kurs = COALESCE(ji.nilai_kurs, 1),
    kode_kurs  = COALESCE(ji.kode_kurs, 'BOOKING')
WHERE (ji.nilai_kurs IS NULL OR ji.kode_kurs IS NULL)
  AND COALESCE(NULLIF(TRIM(ji.valuta_code), ''), 'IDR') = 'IDR';

COMMIT;


-- -------------------------------------------------------------------------------------
-- Bagian C — VERIFIKASI
-- -------------------------------------------------------------------------------------

-- C1. Hitung ulang klasifikasi: GL_OK / CASH / COLLECTION harus 0 (kecuali yang tanpa instance),
--     sisanya hanya UNRESOLVED (koreksi manual).
SELECT category, COUNT(*) AS rows_remaining,
       COUNT(*) FILTER (WHERE instance_target IS NULL) AS without_instance
FROM tmp_ji_backfill_class
GROUP BY category
ORDER BY category;

-- C2. ITEM_INSTANCE_MISMATCH: accountinstance tidak cocok dengan (fl_account, cabang, valuta) → harus 0.
SELECT COUNT(*) AS item_instance_mismatch
FROM transaction.journalitem ji
JOIN transaction.accountinstance ai ON ai.accountinstance_id = ji.accountinstance_id
WHERE ai.account_code <> ji.fl_account
   OR ai.branch_code <> ji.branch_code
   OR ai.currency_code <> COALESCE(NULLIF(TRIM(ji.valuta_code), ''), 'IDR');

-- C3. Sisa baris tanpa instance / nilai_kurs (harus = jumlah UNRESOLVED + tanpa instance di C1).
SELECT COUNT(*) FILTER (WHERE accountinstance_id IS NULL) AS instance_null,
       COUNT(*) FILTER (WHERE nilai_kurs IS NULL)         AS nilai_kurs_null
FROM transaction.journalitem;

DROP VIEW IF EXISTS tmp_ji_backfill_class;
