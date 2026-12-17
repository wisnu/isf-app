# 007 fund-parameter-master — status implementasi

**Status: dibangun (belum di-apply/deploy).** Portal zakat, branch `feat/fund-param`.

- api-python, BFF, seed, web-vue, pytest (18), E2E script: selesai. pytest penuh hijau, vue-tsc bersih.
- Validator PASS, security tanpa HIGH/MEDIUM.
- Deviasi dari specs: `npwz_code` bidang pekerjaan editable oleh ADM (dibutuhkan grup 010).
- Menunggu user: apply `infra/db/migrations/seed/seed-menu-fundraising-parameter.sql` ke `isf_auth_zakat`, restart, jalankan `testing/api-e2e/e2e-fund-parameter-master.sh`.
- Sisa: keunikan/format `npwz_code` (koordinasi 010), test BFF di lingkungan ber-DB.
