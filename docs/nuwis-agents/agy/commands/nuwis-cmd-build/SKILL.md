---
name: nuwis-cmd-build
description: >-
  Build fitur baru dari specs — nuwis-build <nama-fitur> [--type=crud|report|approval] [--portal=zakat|wakaf]. Pipeline orkestrasi nuwis-* (pengganti slash command Claude). Gunakan ketika user menulis "nuwis-build ..." atau meminta alur ini.
---

> **AGY adapter — pipeline `nuwis-build`**
> AGY tidak mendukung slash command kustom. Skill ini aktif saat user menulis
> `nuwis-build <argumen>` atau meminta alur yang sama. Cara membaca langkah di bawah:
> - `{ARGUMEN}` = argumen dari permintaan user (nama modul/fitur, `--portal=`, `--type=`).
> - `@nuwis-X` = delegasikan ke subagent: `invoke_subagent(TypeName="self", Model=<lihat frontmatter role>,
>   Role="nuwis-X", Prompt="Baca .agents/skills/nuwis-X/SKILL.md ... <handoff>")`, atau kerjakan
>   langsung setelah membaca SKILL.md tersebut bila tugasnya kecil.
> - `[PARALEL]` = panggil beberapa `invoke_subagent` sekaligus (atau `run_workflow` untuk banyak modul).
> - "TUNGGU KONFIRMASI" = berhenti dan minta persetujuan user sebelum lanjut.
> - Portal zakat dan wakaf diproses terpisah — jangan cross-apply.

Build fitur baru (bukan migrasi legacy): {ARGUMEN}

1. @nuwis-architect — analisis request dan buat specs + plan:
   - Tentukan tipe: CRUD | Report | Approval
   - Tentukan portal dari argumen atau tanya user
   - Buat docs/todos/{YYYY-MM-DD}-NNN-{slug}/specs.md
   - Buat docs/todos/{YYYY-MM-DD}-NNN-{slug}/plan.md

--- TUNGGU KONFIRMASI USER SEBELUM IMPLEMENTASI ---

2. [PARALEL jika tidak ada dependency]

   @nuwis-db-migrator (jika Report atau tabel baru diperlukan):
   - DWH view specs dari schema-analyst
   - Migration DDL

   @nuwis-python-builder:
   - Module api-python sesuai specs.md
   - Gunakan .agents/skills/nuwis-skill-fastapi-isf/SKILL.md

3. @nuwis-bff-builder:
   - Routes BFF sesuai specs.md
   - Gunakan .agents/skills/nuwis-skill-bff-proxy/SKILL.md

4. @nuwis-seed-gen:
   - Menu + `role_menu_permission` seed
   - Verifikasi 3-way consistency (`menu-keys.ts` + `modules/*/routes.ts` + seed)
   - Gunakan .agents/skills/nuwis-skill-seed-sql/SKILL.md

5. @nuwis-ui-builder:
   - Halaman Vue sesuai specs.md
   - Input: menu_key (dikonfirmasi seed), endpoint (dikonfirmasi BFF)
   - Gunakan .agents/skills/nuwis-skill-vue-isf/SKILL.md

6. @nuwis-test-gen:
   - E2E script untuk semua endpoints
   - Gunakan .agents/skills/nuwis-skill-e2e-script/SKILL.md

7. @nuwis-security-reviewer:
   - Security review semua file hasil langkah 2–6
   - Gunakan .agents/skills/nuwis-skill-security-review/SKILL.md
   - Temuan HIGH = blocker: kembalikan ke builder terkait, lalu review ulang

8. Tampilkan instruksi apply + verify.
