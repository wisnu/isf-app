---
name: nuwis-cmd-analyze
description: >-
  Analisis modul legacy DAF — nuwis-analyze <modul> [--portal=zakat|wakaf]. Pipeline orkestrasi nuwis-* (pengganti slash command Claude). Gunakan ketika user menulis "nuwis-analyze ..." atau meminta alur ini.
---

> **AGY adapter — pipeline `nuwis-analyze`**
> AGY tidak mendukung slash command kustom. Skill ini aktif saat user menulis
> `nuwis-analyze <argumen>` atau meminta alur yang sama. Cara membaca langkah di bawah:
> - `{ARGUMEN}` = argumen dari permintaan user (nama modul/fitur, `--portal=`, `--type=`).
> - `@nuwis-X` = delegasikan ke subagent: `invoke_subagent(TypeName="self", Model=<lihat frontmatter role>,
>   Role="nuwis-X", Prompt="Baca .agents/skills/nuwis-X/SKILL.md ... <handoff>")`, atau kerjakan
>   langsung setelah membaca SKILL.md tersebut bila tugasnya kecil.
> - `[PARALEL]` = panggil beberapa `invoke_subagent` sekaligus (atau `run_workflow` untuk banyak modul).
> - "TUNGGU KONFIRMASI" = berhenti dan minta persetujuan user sebelum lanjut.
> - Portal zakat dan wakaf diproses terpisah — jangan cross-apply.

Jalankan analisis lengkap untuk modul legacy: {ARGUMEN}

Langkah berurutan:

1. @nuwis-legacy-reader — baca semua file relevan di docs/legacy-apps/ yang berkaitan dengan "{ARGUMEN}":
   - Cari di menus/*.mnu untuk entry yang cocok
   - Trace ke dialogs/{path}/ yang relevan
   - Baca _intr.py, _data.py, *.svr, *.dfr
   - Trace scripts/ dan script_modules/ untuk save logic
   - Ikuti panduan di .agents/skills/nuwis-skill-daf-reader/SKILL.md
   - Hasilkan MIGRATION_ANALYSIS lengkap

2. Setelah step 1 selesai — @nuwis-doc-gen — buat docs/todos/{YYYY-MM-DD}-001-analyze-{ARGUMEN}/:
   - specs.md: arsitektur target + Mermaid diagram + endpoint contract
   - plan.md: checklist implementasi per layer

3. Tampilkan ringkasan:
   - Modul, portal, kompleksitas level
   - Daftar fitur dan roles
   - Discriminators yang ditemukan (KRITIS)
   - Rekomendasi workflow (CRUD | Report | Approval)
   - File yang perlu dibuat (dari plan.md)
