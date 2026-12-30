-- guard_sequences.sql — dijalankan runner tepat setelah BEGIN.
-- setval()/nextval() TIDAK ikut rollback, kecuali sequence ditulis ulang dalam transaksi yang sama.
-- ALTER SEQUENCE ... INCREMENT BY <nilai sama> menulis ulang sequence tanpa mengubah nilainya (PG 10+)
-- dan menguncinya, sehingga setval di langkah mana pun batal bila transaksi di-rollback.
-- Efek samping: nextval dari sesi lain menunggu sampai transaksi migrasi selesai.
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT CAST(CAST(c.oid AS regclass) AS text) AS seq, s.seqincrement AS inc
             FROM pg_class c JOIN pg_sequence s ON s.seqrelid = c.oid JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname <> 'information_schema' AND n.nspname NOT LIKE 'pg\_%'
            ORDER BY 1
  LOOP
    EXECUTE format('ALTER SEQUENCE %s INCREMENT BY %s', r.seq, r.inc);
  END LOOP;
END $$;
