---
name: nuwis-cmd-migrate
description: >-
  Full pipeline migrasi dari legacy DAF — nuwis-migrate <modul> [--portal=zakat|wakaf]. Pipeline orkestrasi nuwis-* (pengganti slash command Claude). Gunakan ketika user menulis "nuwis-migrate ..." atau meminta alur ini.
---

> **AGY adapter — pipeline `nuwis-migrate`**
> AGY tidak mendukung slash command kustom. Skill ini aktif saat user menulis
> `nuwis-migrate <argumen>` atau meminta alur yang sama. Cara membaca langkah di bawah:
> - `{ARGUMEN}` = argumen dari permintaan user (nama modul/fitur, `--portal=`, `--type=`).
> - `@nuwis-X` = delegasikan ke subagent: `invoke_subagent(TypeName="self", Model=<lihat frontmatter role>,
>   Role="nuwis-X", Prompt="Baca .agents/skills/nuwis-X/SKILL.md ... <handoff>")`, atau kerjakan
>   langsung setelah membaca SKILL.md tersebut bila tugasnya kecil.
> - `[PARALEL]` = panggil beberapa `invoke_subagent` sekaligus (atau `run_workflow` untuk banyak modul).
> - "TUNGGU KONFIRMASI" = berhenti dan minta persetujuan user sebelum lanjut.
> - Portal zakat dan wakaf diproses terpisah — jangan cross-apply.

Jalankan pipeline migrasi lengkap untuk modul: {ARGUMEN}

Semua langkah dijalankan berurutan. Langkah paralel ditandai [PARALEL].

1. @nuwis-legacy-reader — analisis modul {ARGUMEN} di docs/legacy-apps/
   - Gunakan .agents/skills/nuwis-skill-daf-reader/SKILL.md
   - Hasilkan MIGRATION_ANALYSIS (simpan ke docs/todos/...)

2. @nuwis-doc-gen — buat specs.md + plan.md dari MIGRATION_ANALYSIS
   - Tentukan workflow type (CRUD/Report/Approval)
   - Buat testing/api-e2e/e2e-{slug}.sh template

--- SETELAH ANALISIS + SPECS DIKONFIRMASI ---

3. [PARALEL] @nuwis-db-migrator — jalankan jika laporan atau tabel baru:
   - DWH view jika laporan
   - Migration DDL jika tabel baru
   - Gunakan .agents/skills/nuwis-skill-pg-migration/SKILL.md

4. [PARALEL] @nuwis-python-builder — generate modul api-python:
   - router.py, service.py, schema.py
   - Sertakan DISCRIMINATORS dari MIGRATION_ANALYSIS
   - Gunakan .agents/skills/nuwis-skill-fastapi-isf/SKILL.md

5. @nuwis-bff-builder — generate routes BFF:
   - Proxy endpoints dengan require_menu()
   - Stream laporan jika report module
   - Gunakan .agents/skills/nuwis-skill-bff-proxy/SKILL.md

6. @nuwis-seed-gen — generate menu + `role_menu_permission` seed SQL:
   - Gunakan .agents/skills/nuwis-skill-seed-sql/SKILL.md
   - Verifikasi 3-way consistency (`menu-keys.ts` + `modules/*/routes.ts` + seed)

7. @nuwis-ui-builder — generate halaman Vue:
   - Input: menu_key (dari seed), endpoint (dari BFF), fields (dari MIGRATION_ANALYSIS)
   - Gunakan .agents/skills/nuwis-skill-vue-isf/SKILL.md

8. @nuwis-test-gen — generate E2E script:
   - testing/api-e2e/e2e-{slug}.sh dengan semua CRUD covered
   - Gunakan .agents/skills/nuwis-skill-e2e-script/SKILL.md

9. @nuwis-validator — validasi parity:
   - Bandingkan MIGRATION_ANALYSIS dengan implementasi baru
   - Gunakan .agents/skills/nuwis-skill-parity-check/SKILL.md
   - Laporkan semua gap

10. @nuwis-security-reviewer — security review fitur:
    - Lingkup: semua file yang dibuat/diubah di langkah 3–8
    - Gunakan .agents/skills/nuwis-skill-security-review/SKILL.md
    - Temuan HIGH = blocker: kembalikan ke builder terkait sebelum apply

11. Tampilkan instruksi apply:
    ```bash
    # Apply DB migration (jika ada, baca DSN dari infra/.env):
    bash -c 'set -a && source infra/.env && set +a && psql "${DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -f infra/db/migrations/V{NNN}__...sql'

    # Apply seed (dev zakat gunakan ISF_AUTH_DATABASE_URL_ZAKAT → isf_auth_zakat_dev):
    bash -c 'set -a && source infra/.env && set +a && psql "${ISF_AUTH_DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -f infra/db/migrations/seed/{slug}-seed.sql'

    # Restart:
    cd infra && podman-compose -f docker-compose.{portal}.yml restart api-python bff-api web-vue

    # E2E test:
    bash testing/api-e2e/e2e-{slug}.sh
    ```
