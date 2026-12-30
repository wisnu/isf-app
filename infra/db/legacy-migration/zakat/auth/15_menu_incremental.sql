-- 15_menu_incremental.sql — menu + izin peran isf-app SETELAH snapshot 12_reference_data.sql (portal ZAKAT).
-- Memanggil seed asli di infra/db/migrations/seed/. Seed menu menaikkan isf_auth.menu_cache_version → dibuat lebih dulu.
-- Aman diulang: izin yang dicabut/diberi admin pada menu lama dipertahankan (15b); backfill hanya sekali (15a).
-- Menu baru: tambahkan \ir di sini + menu_key-nya di 16_postcheck_incremental.sql.
\ir ../../../migrations/isf_auth/add-menu-cache-version.sql
\ir ../../../migrations/seed/seed-menu-dashboard-consolidated.sql
\ir ../../../migrations/seed/seed-menu-accounting-period.sql
\ir ../../../migrations/seed/seed-menu-accounting-period-write.sql
\ir ../../../migrations/seed/seed-menu-closing.sql
\ir ../../../migrations/seed/seed-menu-cash-advance-monitor.sql
\ir ../../../migrations/seed/seed-menu-receivable-external-debtors.sql
\ir ../../../migrations/seed/seed-menu-upload-zis-multi-bank.sql
\ir 15a_backfill_role_menu_actions.sql
\ir ../../../migrations/seed/seed-menu-upload-zis-non-routine.sql
\ir ../../../migrations/seed/seed-menu-fundraising-parameter.sql
\ir ../../../migrations/seed/seed-menu-fundraising-reports.sql
\ir ../../../migrations/seed/seed-menu-zis-account-manager.sql
\ir ../../../migrations/seed/seed-menu-fund-otorisasi.sql
\ir ../../../migrations/seed/seed-menu-fundraising-target.sql
\ir ../../../migrations/seed/seed-menu-fundraising-donor-extras.sql
\ir ../../../migrations/seed/menu-fundraising-notification.sql
\ir ../../../migrations/seed/seed-menu-hr-otorisasi.sql
\ir ../../../migrations/seed/seed-menu-ga-fixed-asset.sql
\ir ../../../migrations/seed/seed-menu-ga-atk-inventory.sql
\ir ../../../migrations/seed/seed-menu-ga-external-relations.sql
\ir ../../../migrations/seed/seed-menu-hr-org-master.sql
\ir ../../../migrations/seed/seed-menu-hr-employee-career.sql
\ir ../../../migrations/seed/seed-menu-hr-attendance-leave.sql
\ir ../../../migrations/seed/seed-menu-hr-payroll.sql
\ir ../../../migrations/seed/seed-menu-hr-performance.sql
\ir ../../../migrations/seed/update-menu-route-path-english.sql
\ir 15b_keep_admin_decisions.sql
