---
description: "Security review — /nuwis-security [fitur-slug | pr=<N> | base=<ref> | path=<dir> --full] [--portal=zakat|wakaf]"
---

Security review isf-app: $ARGUMENTS

1. Tentukan lingkup dari argumen:
   - kosong → diff branch saat ini vs `origin/main` + perubahan belum di-commit
   - `<fitur-slug>` → file di `docs/todos/*-<slug>/plan.md`
   - `pr=<N>` → `gh pr diff <N>`
   - `base=<ref>` → `git diff --merge-base <ref>`
   - `path=<dir> --full` → audit penuh direktori (termasuk isu lama, boleh LOW)

2. @nuwis-security-reviewer — jalankan review:
   - Gunakan .claude/skills/nuwis-skill-security-review.md
   - Checklist A (BFF authz/branch) – F (logging & data sensitif)
   - Filter false positive, confidence ≥ 8

3. Tampilkan security report apa adanya, lalu ringkasan:
   - Jumlah HIGH / MEDIUM
   - Untuk setiap HIGH: builder yang tepat untuk fix
     (BFF → @nuwis-bff-builder, api-python → @nuwis-python-builder, Vue → @nuwis-ui-builder,
      migration/seed → @nuwis-db-migrator / @nuwis-seed-gen)

4. Jangan memperbaiki otomatis — tanya user dulu apakah temuan mau di-fix.
