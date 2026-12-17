-- Sinkronkan transaction.seq_transactionnumber dengan nomor legacy yang sudah terpakai.
-- Target: business DB (dev: mziss_laz_dev). Produksi hanya dengan instruksi eksplisit.
--
-- Generator api-python membentuk nomor `{prefix}{nextval:07d}` untuk transactionno (KM-/KK-...)
-- dan journal_no (SD001./DD001....). Bila sequence di bawah nomor legacy, nomor baru bisa bentrok:
-- modul Upload ZIS Non Rutin menolak, modul lain (fund_collection dst.) bisa membuat nomor ganda.
--
-- Idempoten & hanya MAJU: setval ke max(nomor 7 digit terpakai, last_value) + margin.
-- Jalankan ulang aman. Pratinjau dulu dengan bagian SELECT di bawah.

SELECT
  (SELECT last_value FROM transaction.seq_transactionnumber) AS seq_now,
  (SELECT max(CAST(right(transactionno, 7) AS bigint)) FROM transaction.transaction
     WHERE transactionno ~ '[0-9]{7}$') AS max_transactionno,
  (SELECT max(CAST(right(journal_no, 7) AS bigint)) FROM transaction.journal
     WHERE journal_no ~ '[0-9]{7}$') AS max_journal_no;

SELECT setval(
  'transaction.seq_transactionnumber',
  GREATEST(
    (SELECT last_value FROM transaction.seq_transactionnumber),
    COALESCE((SELECT max(CAST(right(transactionno, 7) AS bigint)) FROM transaction.transaction
                WHERE transactionno ~ '[0-9]{7}$'), 0) + 1000,
    COALESCE((SELECT max(CAST(right(journal_no, 7) AS bigint)) FROM transaction.journal
                WHERE journal_no ~ '[0-9]{7}$'), 0) + 1000
  ),
  true
) AS seq_after;
