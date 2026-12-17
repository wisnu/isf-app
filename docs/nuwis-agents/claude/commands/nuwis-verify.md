---
description: "Verifikasi implementasi fitur — /nuwis-verify <fitur-slug> [--portal=zakat|wakaf]"
---

Verifikasi implementasi fitur: $ARGUMENTS

1. @nuwis-validator — cek parity:
   - Cari MIGRATION_ANALYSIS di docs/todos/ untuk slug "$ARGUMENTS"
   - Bandingkan dengan implementasi di apps_{portal}/
   - Gunakan .claude/skills/nuwis-skill-parity-check.md
   - Hasilkan parity report

2. Cek 3-way consistency (tanpa agent):
   - grep menu_key di `apps_{portal}/web-vue/src/shared/constants/menu-keys.ts`
   - grep `meta.menu_key` di `apps_{portal}/web-vue/src/modules/*/routes.ts`
   - psql check (baca DSN dari `infra/.env` tanpa mencetak secret):
     `SELECT m.menu_key, rmp.role_id, rmp.action FROM isf_auth.menu m LEFT JOIN isf_auth.role_menu_permission rmp ON rmp.menu_key = m.menu_key WHERE m.menu_key LIKE '...'`

3. @nuwis-security-reviewer — security review fitur "$ARGUMENTS":
   - Lingkup: file di docs/todos/*-$ARGUMENTS/plan.md
   - Gunakan .claude/skills/nuwis-skill-security-review.md

4. Tampilkan instruksi menjalankan E2E:
   ```bash
   bash testing/api-e2e/e2e-$ARGUMENTS.sh
   ```

5. Tampilkan summary:
   - Field coverage: X/Y fields
   - Role coverage: roles yang ada vs yang dibutuhkan
   - Discriminators: covered / missing
   - Security: PASS / N HIGH, M MEDIUM
   - Recommended actions untuk setiap gap
