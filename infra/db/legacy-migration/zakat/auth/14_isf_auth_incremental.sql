-- 14_isf_auth_incremental.sql — tabel isf_auth yang ditambahkan SETELAH snapshot 11_schema_isf_auth.sql.
-- TIDAK di-generate: meng-include migrasi kanonik di infra/db/migrations/isf_auth/ (satu sumber DDL).
-- Semua idempoten (IF NOT EXISTS) dan kompatibel PostgreSQL 12 → tetap aman setelah 11 di-regenerate
-- dari DB referensi yang sudah memuat tabel-tabel ini. Dijalankan runner setelah 12, dalam transaksi yang sama.
-- Tambahkan baris \ir di sini untuk setiap migrasi isf_auth baru yang dipakai bff-api zakat.
\ir 14a_permission_state.sql
\ir ../../../migrations/isf_auth/add-push-subscription.sql
\ir ../../../migrations/isf_auth/add-user-session-and-passkey.sql
\ir ../../../migrations/isf_auth/add-export-job.sql
\ir ../../../migrations/isf_auth/add-session-version-and-login-failure.sql
\ir ../../../migrations/isf_auth/add-announcement.sql
\ir ../../../migrations/isf_auth/add-password-changed-at.sql
-- Menu seed fitur baru (setelah 12 snapshot); idempoten (ON CONFLICT).
\ir ../../../migrations/seed/seed-menu-announcement.sql
