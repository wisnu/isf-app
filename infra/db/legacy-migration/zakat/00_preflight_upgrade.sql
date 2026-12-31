-- 00_preflight_upgrade.sql — guard `run_migration.sh <db> --upgrade`: DB sudah dimigrasi tools versi
-- sebelumnya (01–05), tinggal menambah 06. READ-ONLY.
DO $$
DECLARE n int := 0;
BEGIN
  IF to_regclass('otorisasi.submission') IS NULL OR to_regclass('otorisasi.entity_config') IS NULL
     OR to_regclass('dwh.dim_branch') IS NULL THEN
    RAISE EXCEPTION 'PREFLIGHT: % belum dimigrasi — jalankan run_migration.sh tanpa --upgrade', current_database();
  END IF;
  IF EXISTS (SELECT 1 FROM transaction.account WHERE account_code = '410103' AND account_name ILIKE '%WAKAF%') THEN
    RAISE EXCEPTION 'PREFLIGHT: ini DB wakaf (akun 410103 wakaf)';
  END IF;
  -- Tanpa kolom dispatch_started_at (otorisasi/006), submission PROCESSING tidak diketahui sudah terposting atau
  -- belum; setelah upgrade sweeper akan menganggapnya "belum mulai" → PENDING → bisa posting ganda.
  IF NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'otorisasi'
                 AND table_name = 'submission' AND column_name = 'dispatch_started_at') THEN
    SELECT count(*) INTO n FROM otorisasi.submission WHERE status = 'PROCESSING';
    IF n > 0 THEN
      RAISE EXCEPTION 'PREFLIGHT: % submission masih PROCESSING — hentikan api-python dan pastikan status posting-nya dulu', n;
    END IF;
  END IF;
  RAISE NOTICE 'PREFLIGHT (upgrade) OK — server %, db %', current_setting('server_version'), current_database();
END $$;
