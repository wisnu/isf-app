-- Kolom waktu ganti password terakhir (pengingat rotasi password di modal pengumuman).
-- Fitur: docs/todos/2026-12-24-001-announcement (bagian "Pengingat rotasi password").
-- Idempoten. Terapkan ke isf_auth_*_dev dahulu; prod lewat prosedur deploy terpisah.
-- Catatan: pakai CAST(), bukan operator '::'.
-- Tanpa BEGIN/COMMIT: di-\ir oleh legacy-migration/zakat/auth/14 yang berjalan dalam satu transaksi.
-- Baseline: baris lama diisi NOW() (hitung mundur masa berlaku mulai hari migrasi).

ALTER TABLE isf_auth.user_credentials
    ADD COLUMN IF NOT EXISTS password_changed_at TIMESTAMPTZ;

UPDATE isf_auth.user_credentials SET password_changed_at = NOW() WHERE password_changed_at IS NULL;

ALTER TABLE isf_auth.user_credentials ALTER COLUMN password_changed_at SET DEFAULT NOW();
ALTER TABLE isf_auth.user_credentials ALTER COLUMN password_changed_at SET NOT NULL;
