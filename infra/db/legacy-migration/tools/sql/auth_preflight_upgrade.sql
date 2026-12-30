-- auth_preflight_upgrade.sql — guard mode "upgrade": auth DB sudah di-init tools versi sebelumnya. READ-ONLY.
DO $$
DECLARE n int;
BEGIN
  IF EXISTS (SELECT 1 FROM pg_namespace WHERE nspname IN ('transaction','enterprise','program')) THEN
    RAISE EXCEPTION 'PREFLIGHT(auth): % berisi schema bisnis legacy — ini business DB, bukan auth DB', current_database();
  END IF;
  IF to_regclass('isf_auth.users') IS NULL OR to_regclass('isf_auth.role_menu_permission') IS NULL THEN
    RAISE EXCEPTION 'PREFLIGHT(auth): % belum di-init — pakai mode "init"', current_database();
  END IF;
  SELECT count(*) INTO n FROM isf_auth.users;
  IF n = 0 THEN RAISE EXCEPTION 'PREFLIGHT(auth): isf_auth.users kosong — jalankan "sync-users" dulu'; END IF;
  RAISE NOTICE 'PREFLIGHT(auth, upgrade) OK — server %, db %, % user', current_setting('server_version'), current_database(), n;
END $$;
