---
name: nuwis-cmd-security
description: >-
  Security review — nuwis-security [fitur-slug | pr=<N> | base=<ref> | path=<dir> --full] [--portal=zakat|wakaf]. Pipeline orkestrasi nuwis-* (pengganti slash command Claude). Gunakan ketika user menulis "nuwis-security ..." atau meminta alur ini.
---

> **AGY adapter — pipeline `nuwis-security`**
> AGY tidak mendukung slash command kustom. Skill ini aktif saat user menulis
> `nuwis-security <argumen>` atau meminta alur yang sama. Cara membaca langkah di bawah:
> - `{ARGUMEN}` = argumen dari permintaan user (nama modul/fitur, `--portal=`, `--type=`).
> - `@nuwis-X` = delegasikan ke subagent: `invoke_subagent(TypeName="self", Model=<lihat frontmatter role>,
>   Role="nuwis-X", Prompt="Baca .agents/skills/nuwis-X/SKILL.md ... <handoff>")`, atau kerjakan
>   langsung setelah membaca SKILL.md tersebut bila tugasnya kecil.
> - `[PARALEL]` = panggil beberapa `invoke_subagent` sekaligus (atau `run_workflow` untuk banyak modul).
> - "TUNGGU KONFIRMASI" = berhenti dan minta persetujuan user sebelum lanjut.
> - Portal zakat dan wakaf diproses terpisah — jangan cross-apply.

Security review isf-app: {ARGUMEN}

1. Tentukan lingkup dari argumen:
   - kosong → diff branch saat ini vs `origin/main` + perubahan belum di-commit
   - `<fitur-slug>` → file di `docs/todos/*-<slug>/plan.md`
   - `pr=<N>` → `gh pr diff <N>`
   - `base=<ref>` → `git diff --merge-base <ref>`
   - `path=<dir> --full` → audit penuh direktori (termasuk isu lama, boleh LOW)

2. @nuwis-security-reviewer — jalankan review:
   - Gunakan .agents/skills/nuwis-skill-security-review/SKILL.md
   - Checklist A (BFF authz/branch) – F (logging & data sensitif)
   - Filter false positive, confidence ≥ 8

3. Tampilkan security report apa adanya, lalu ringkasan:
   - Jumlah HIGH / MEDIUM
   - Untuk setiap HIGH: builder yang tepat untuk fix
     (BFF → @nuwis-bff-builder, api-python → @nuwis-python-builder, Vue → @nuwis-ui-builder,
      migration/seed → @nuwis-db-migrator / @nuwis-seed-gen)

4. Jangan memperbaiki otomatis — tanya user dulu apakah temuan mau di-fix.
