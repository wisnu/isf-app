-- 15b_keep_admin_decisions.sql — dipanggil di akhir 15: seed yang diulang tidak boleh membatalkan keputusan admin.
-- Bila 15 sudah pernah diterapkan (menu dari seed terakhirnya sudah ada sebelum transaksi ini), izin pada menu yang
-- sudah ada dikembalikan persis ke keadaan sebelumnya: yang dicabut admin tetap tercabut, yang diberi admin tetap ada.
-- Hanya menu BARU dan backfill pertama (15a) yang boleh mengubah izin.
-- Seed izin baru untuk menu LAMA → \ir SETELAH file ini, dan pastikan sendiri aman diulang.
DO $$
DECLARE n_del int := 0; n_ins int := 0; v text;
BEGIN
  -- Upgrade ulang: izin yang kosong bisa berarti dicabut admin → 16 cukup memperingatkan, tidak menggagalkan.
  IF EXISTS (SELECT 1 FROM legacymig_perm_before WHERE updated_by = 'BACKFILL-ACTIONS') THEN
    PERFORM set_config('isf.izin_lunak', '1', true);
  END IF;
  IF EXISTS (SELECT 1 FROM legacymig_menu_before WHERE menu_key = 'hr.performance.appraisals') THEN
    DELETE FROM isf_auth.role_menu_permission p
     WHERE p.updated_by IS DISTINCT FROM 'BACKFILL-ACTIONS'
       AND p.menu_key IN (SELECT menu_key FROM legacymig_menu_before)
       AND NOT EXISTS (SELECT 1 FROM legacymig_perm_before b
                        WHERE b.role_id = p.role_id AND b.menu_key = p.menu_key AND b.action = p.action);
    GET DIAGNOSTICS n_del = ROW_COUNT;
    INSERT INTO isf_auth.role_menu_permission
    SELECT * FROM legacymig_perm_before ON CONFLICT DO NOTHING;
    GET DIAGNOSTICS n_ins = ROW_COUNT;
    IF n_del + n_ins > 0 THEN
      RAISE NOTICE 'IZIN: keputusan admin dipertahankan (% izin tetap tercabut, % izin tetap ada)', n_del, n_ins;
    END IF;
  END IF;

  SELECT string_agg(role_id || ' +' || n, ', ' ORDER BY role_id) INTO v FROM (
    SELECT role_id, count(*) AS n FROM isf_auth.role_menu_permission p
     WHERE NOT EXISTS (SELECT 1 FROM legacymig_perm_before b
                        WHERE b.role_id = p.role_id AND b.menu_key = p.menu_key AND b.action = p.action)
     GROUP BY role_id) s;
  RAISE NOTICE 'IZIN bertambah per peran: %', COALESCE(v, 'tidak ada');
  SELECT count(*) INTO n_del FROM legacymig_perm_before b
   WHERE NOT EXISTS (SELECT 1 FROM isf_auth.role_menu_permission p
                      WHERE b.role_id = p.role_id AND b.menu_key = p.menu_key AND b.action = p.action);
  RAISE NOTICE 'IZIN dihapus: %', n_del;
END $$;
