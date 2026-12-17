---
name: nuwis-cmd-doc
description: >-
  Generate dokumentasi untuk fitur — nuwis-doc <fitur-slug> [--type=specs|adr|runbook]. Pipeline orkestrasi nuwis-* (pengganti slash command Claude). Gunakan ketika user menulis "nuwis-doc ..." atau meminta alur ini.
---

> **AGY adapter — pipeline `nuwis-doc`**
> AGY tidak mendukung slash command kustom. Skill ini aktif saat user menulis
> `nuwis-doc <argumen>` atau meminta alur yang sama. Cara membaca langkah di bawah:
> - `{ARGUMEN}` = argumen dari permintaan user (nama modul/fitur, `--portal=`, `--type=`).
> - `@nuwis-X` = delegasikan ke subagent: `invoke_subagent(TypeName="self", Model=<lihat frontmatter role>,
>   Role="nuwis-X", Prompt="Baca .agents/skills/nuwis-X/SKILL.md ... <handoff>")`, atau kerjakan
>   langsung setelah membaca SKILL.md tersebut bila tugasnya kecil.
> - `[PARALEL]` = panggil beberapa `invoke_subagent` sekaligus (atau `run_workflow` untuk banyak modul).
> - "TUNGGU KONFIRMASI" = berhenti dan minta persetujuan user sebelum lanjut.
> - Portal zakat dan wakaf diproses terpisah — jangan cross-apply.

Generate dokumentasi untuk: {ARGUMEN}

@nuwis-doc-gen — buat dokumentasi berdasarkan implementasi yang ada:

1. Baca implementasi aktual:
   - specs.md yang ada di docs/todos/ (jika ada)
   - Kode di apps_{portal}/ untuk fitur terkait
   - testing/api-e2e/e2e-{ARGUMEN}.sh (jika ada)

2. Buat atau update docs/todos/{YYYY-MM-DD}-NNN-{ARGUMEN}/:
   - specs.md: arsitektur + Mermaid sequence diagram + API contract
   - plan.md: checklist implementasi (update status untuk yang sudah selesai)
   - adr-001.md: ADR jika ada keputusan arsitektur yang significant

3. Jika --type=runbook, buat runbook.md:
   - Cara deploy (apply migration, seed, restart)
   - Cara rollback
   - Cara test
   - Known issues / gotchas

4. Tampilkan link ke semua dokumen yang dibuat/diupdate.
