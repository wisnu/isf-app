-- 14a_permission_state.sql — dipanggil di awal 14 (hanya lewat runner: tabel sementara hidup sepanjang transaksi).
-- Mencatat menu & izin sebelum seed berjalan, supaya 15b bisa menjaga keputusan admin saat upgrade diulang.
CREATE TEMP TABLE legacymig_menu_before ON COMMIT DROP AS SELECT menu_key FROM isf_auth.menu;
CREATE TEMP TABLE legacymig_perm_before ON COMMIT DROP AS SELECT * FROM isf_auth.role_menu_permission;
