-- 06b_backup_performance.sql — sebelum personalia/007, yang MENGHAPUS data kinerja yatim/duplikat.
-- 007 hanya mencadangkan saat tabel zz_bak_20261206_* BELUM ada; pada pengulangan, baris yatim baru akan
-- terhapus tanpa cadangan. Di sini baris itu ditambahkan ke cadangan yang sudah ada (kolom yang sama saja).
-- 007 juga mengubah employee.targetachievementid → nilai lama disimpan. Predikat = predikat DELETE/UPDATE 007.
CREATE TABLE IF NOT EXISTS personalia.zz_bak_legacymig_employee_target AS
  SELECT employeeid, targetachievementid FROM personalia.employee WITH NO DATA;

DO $$
DECLARE
  r record; v_del int; v_total int; v_new int; v_cols text;
  dup constant text := 't.employeeid IS NOT NULL AND t.periodyear IS NOT NULL AND EXISTS (SELECT 1 FROM personalia.targetachievement k '
    'WHERE k.employeeid = t.employeeid AND k.periodyear = t.periodyear AND k.targetachievementid > t.targetachievementid)';
BEGIN
  FOR r IN SELECT * FROM (VALUES
      ('performanceitem', 'b.performanceitemid = t.performanceitemid',
       'NOT EXISTS (SELECT 1 FROM personalia.performanceappraisal p WHERE p.performanceappraisalid = t.performanceappraisalid)'),
      ('performanceworkunitparameter', 'b.workunitid = t.workunitid AND b.parameterid = t.parameterid',
       'NOT EXISTS (SELECT 1 FROM personalia.workunit u WHERE u.workunitid = t.workunitid)'),
      ('targetachievement', 'b.targetachievementid = t.targetachievementid', dup)) x(tbl, pk, pred)
  LOOP
    EXECUTE format('SELECT count(*), count(*) FILTER (WHERE %s) FROM personalia.%I t', r.pred, r.tbl) INTO v_total, v_del;
    v_new := v_del;  -- cadangan belum ada → dibuat 007 sendiri
    IF to_regclass('personalia.zz_bak_20261206_' || r.tbl) IS NOT NULL THEN
      SELECT string_agg(quote_ident(attname), ', ' ORDER BY attnum) INTO v_cols FROM pg_attribute
       WHERE attrelid = to_regclass('personalia.zz_bak_20261206_' || r.tbl) AND attnum > 0 AND NOT attisdropped;
      EXECUTE format('INSERT INTO personalia.%I (%s) SELECT %s FROM personalia.%I t WHERE %s AND NOT EXISTS (SELECT 1 FROM personalia.%I b WHERE %s)',
        'zz_bak_20261206_' || r.tbl, v_cols, v_cols, r.tbl, r.pred, 'zz_bak_20261206_' || r.tbl, r.pk);
      GET DIAGNOSTICS v_new = ROW_COUNT;
    END IF;
    RAISE NOTICE 'HAPUS personalia/007: % % dari % baris; dicadangkan baru % → personalia.zz_bak_20261206_%',
      r.tbl, v_del, v_total, v_new, r.tbl;
  END LOOP;

  EXECUTE 'INSERT INTO personalia.zz_bak_legacymig_employee_target SELECT e.employeeid, e.targetachievementid FROM personalia.employee e '
          'WHERE e.targetachievementid IN (SELECT t.targetachievementid FROM personalia.targetachievement t WHERE ' || dup || ')';
  GET DIAGNOSTICS v_new = ROW_COUNT;
  RAISE NOTICE 'UBAH personalia/007: employee.targetachievementid % baris → personalia.zz_bak_legacymig_employee_target', v_new;
END $$;
