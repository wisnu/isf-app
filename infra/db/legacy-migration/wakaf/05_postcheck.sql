-- 05_postcheck.sql — Verifikasi setelah migrasi wakaf (dalam transaksi yang sama;
-- bila ada assert gagal → seluruh migrasi di-ROLLBACK otomatis).
-- Angka ekspektasi = hasil diff mziss_wakaf_origin vs mziss_wakaf (2026-11-18).

SET client_min_messages = notice;  -- 03 (pg_dump) menyetel 'warning'

DO $$
DECLARE
  n int;
  v text;
BEGIN
  -- Index tambahan di tabel legacy (lihat 01, accounttransactionitem)
  IF to_regclass('transaction.idx_accounttransactionitem_accountno') IS NULL THEN
    RAISE EXCEPTION 'POSTCHECK: index transaction.idx_accounttransactionitem_accountno belum ada';
  END IF;

  SELECT count(*) INTO n FROM information_schema.tables WHERE table_schema='dwh' AND table_type='BASE TABLE';
  IF n <> 13 THEN RAISE EXCEPTION 'POSTCHECK: dwh tables = % (expected 13)', n; END IF;

  SELECT count(*) INTO n FROM information_schema.views WHERE table_schema='dwh';
  IF n <> 4 THEN RAISE EXCEPTION 'POSTCHECK: dwh views = % (expected 4)', n; END IF;

  SELECT string_agg(x, ', ') INTO v FROM (VALUES
      ('transaction','budgetowner','tglubah'),
      ('transaction','budgetowner','userpengubah'),
      ('transaction','budgetowner','terminalubah')) c(s,t,x)
  WHERE NOT EXISTS (SELECT 1 FROM information_schema.columns
                    WHERE table_schema=c.s AND table_name=c.t AND column_name=c.x);
  IF v IS NOT NULL THEN RAISE EXCEPTION 'POSTCHECK: kolom belum ada: %', v; END IF;

  -- Semua view dwh harus bisa dieksekusi terhadap data legacy (deteksi kolom/tipe hilang)
  FOR v IN SELECT table_name FROM information_schema.views WHERE table_schema='dwh' ORDER BY 1 LOOP
    EXECUTE format('SELECT 1 FROM dwh.%I LIMIT 0', v);
  END LOOP;

  RAISE NOTICE 'POSTCHECK OK';
END $$;

-- Ringkasan (informasi)
SELECT 'dwh tables' AS item, count(*) AS n FROM information_schema.tables WHERE table_schema='dwh' AND table_type='BASE TABLE'
UNION ALL SELECT 'dwh views', count(*) FROM information_schema.views WHERE table_schema='dwh'
UNION ALL SELECT 'budgetowner', count(*) FROM transaction.budgetowner;
