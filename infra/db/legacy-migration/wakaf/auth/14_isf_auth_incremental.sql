-- 14_isf_auth_incremental.sql — tabel isf_auth yang ditambahkan SETELAH snapshot 11_schema_isf_auth.sql.
-- TIDAK di-generate: meng-include migrasi kanonik di infra/db/migrations/isf_auth/ (satu sumber DDL).
-- Semua idempoten (IF NOT EXISTS) dan kompatibel PostgreSQL 12. Dijalankan runner setelah 12.
-- Wakaf: push + session/passkey + login_failure/session_version + password_changed_at (export_job belum dipakai bff-api wakaf — tambahkan bila fitur di-mirror).
\ir ../../../migrations/isf_auth/add-push-subscription.sql
\ir ../../../migrations/isf_auth/add-user-session-and-passkey.sql
\ir ../../../migrations/isf_auth/add-session-version-and-login-failure.sql
-- tools/provision_auth_users.py (dipakai kedua portal) mengisi password_changed_at.
\ir ../../../migrations/isf_auth/add-password-changed-at.sql
