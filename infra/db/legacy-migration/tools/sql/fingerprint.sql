-- fingerprint.sql — sidik jari struktur + nilai sequence; dibandingkan sebelum/sesudah --dry-run.
SELECT md5(coalesce(string_agg(x, E'\n' ORDER BY x COLLATE "C"), '')) FROM (
  WITH ns AS (SELECT oid, nspname FROM pg_namespace WHERE nspname <> 'information_schema' AND nspname NOT LIKE 'pg\_%')
  SELECT concat_ws('|', 'schema', nspname) AS x FROM ns
  UNION ALL SELECT concat_ws('|', 'rel', c.oid, c.relname, c.relkind, c.relfilenode) FROM pg_class c JOIN ns ON ns.oid = c.relnamespace
  UNION ALL SELECT concat_ws('|', 'col', a.attrelid, a.attnum, a.attname, a.atttypid, a.atttypmod, a.attnotnull, a.attisdropped)
              FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid JOIN ns ON ns.oid = c.relnamespace WHERE a.attnum > 0
  UNION ALL SELECT concat_ws('|', 'def', d.adrelid, d.adnum, pg_get_expr(d.adbin, d.adrelid))
              FROM pg_attrdef d JOIN pg_class c ON c.oid = d.adrelid JOIN ns ON ns.oid = c.relnamespace
  UNION ALL SELECT concat_ws('|', 'con', c.conrelid, c.conname, c.convalidated) FROM pg_constraint c JOIN ns ON ns.oid = c.connamespace
  UNION ALL SELECT concat_ws('|', 'fn', p.oid, p.proname, md5(p.prosrc)) FROM pg_proc p JOIN ns ON ns.oid = p.pronamespace
  UNION ALL SELECT concat_ws('|', 'trg', t.tgrelid, t.tgname) FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid JOIN ns ON ns.oid = c.relnamespace
  UNION ALL SELECT concat_ws('|', 'seq', schemaname, sequencename, last_value) FROM pg_sequences
) s;
