-- 00_preflight.sql — Pemeriksaan sebelum migrasi legacy → isf-app (portal WAKAF)
-- Target  : DB legacy produksi (contoh: mziss_wakaf_origin, asal dump "isocial_wakaf", PG 12.22)
-- Sifat   : READ-ONLY. Gagal (RAISE EXCEPTION) bila prasyarat tidak terpenuhi,
--           sehingga run_migration.sh berhenti sebelum ada perubahan apa pun.
-- Kompatibel PostgreSQL 12+.

DO $$
DECLARE
  v_missing text;
BEGIN
  -- 1) Migrasi belum pernah dijalankan
  IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = 'dwh') THEN
    RAISE EXCEPTION 'PREFLIGHT: schema dwh sudah ada — migrasi sudah pernah dijalankan (lihat 99_rollback.sql)';
  END IF;

  -- 2) Schema legacy wajib ada
  SELECT string_agg(s, ', ') INTO v_missing
  FROM unnest(ARRAY['accounting','enterprise','fund','personalia','program','transaction']) s
  WHERE NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname = s);
  IF v_missing IS NOT NULL THEN
    RAISE EXCEPTION 'PREFLIGHT: schema legacy tidak ditemukan: % — apakah ini DB legacy wakaf?', v_missing;
  END IF;

  -- 3) Tabel legacy yang di-ALTER / dirujuk view dwh wajib ada
  SELECT string_agg(t, ', ') INTO v_missing
  FROM unnest(ARRAY[
    'transaction.budgetowner','transaction.transaction','transaction.transactionitem',
    'transaction.account','transaction.financialaccount','enterprise.cabang'
  ]) t
  WHERE to_regclass(t) IS NULL;
  IF v_missing IS NOT NULL THEN
    RAISE EXCEPTION 'PREFLIGHT: tabel legacy tidak ditemukan: %', v_missing;
  END IF;

  -- 4) Portal guard: zakat & wakaf berbagi transactioncode (SD001 dst.), pembeda = COA.
  --    Di DB wakaf akun 410103 = "PENERIMAAN OPERASIONAL WAKAF ..."; di zakat = "... ZAKAT PROFESI".
  IF NOT EXISTS (SELECT 1 FROM transaction.account
                 WHERE account_code = '410103' AND account_name ILIKE '%WAKAF%') THEN
    RAISE EXCEPTION 'PREFLIGHT: akun 410103 bukan akun wakaf — bukan DB wakaf? (pakai skrip zakat/)';
  END IF;

  RAISE NOTICE 'PREFLIGHT OK — server %, db %', current_setting('server_version'), current_database();
END $$;
