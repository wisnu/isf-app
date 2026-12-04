---
name: nuwis-cmd-verify
description: >-
  Verifikasi implementasi fitur — nuwis-verify <fitur-slug> [--portal=zakat|wakaf]. Pipeline orkestrasi nuwis-* (pengganti slash command Claude). Gunakan ketika user menulis "nuwis-verify ..." atau meminta alur ini.
---

> **AGY adapter — pipeline `nuwis-verify`**
> AGY tidak mendukung slash command kustom. Skill ini aktif saat user menulis
> `nuwis-verify <argumen>` atau meminta alur yang sama. Cara membaca langkah di bawah:
> - `{ARGUMEN}` = argumen dari permintaan user (nama modul/fitur, `--portal=`, `--type=`).
> - `@nuwis-X` = delegasikan ke subagent: `invoke_subagent(TypeName="self", Model=<lihat frontmatter role>,
>   Role="nuwis-X", Prompt="Baca .agents/skills/nuwis-X/SKILL.md ... <handoff>")`, atau kerjakan
>   langsung setelah membaca SKILL.md tersebut bila tugasnya kecil.
> - `[PARALEL]` = panggil beberapa `invoke_subagent` sekaligus (atau `run_workflow` untuk banyak modul).
> - "TUNGGU KONFIRMASI" = berhenti dan minta persetujuan user sebelum lanjut.
> - Portal zakat dan wakaf diproses terpisah — jangan cross-apply.

Verifikasi implementasi fitur: {ARGUMEN}

1. @nuwis-validator — cek parity:
   - Cari MIGRATION_ANALYSIS di docs/todos/ untuk slug "{ARGUMEN}"
   - Bandingkan dengan implementasi di apps_{portal}/
   - Gunakan .agents/skills/nuwis-skill-parity-check/SKILL.md
   - Hasilkan parity report

2. Cek 3-way consistency (tanpa agent):
   - grep menu_key di lib/menu/registry.ts
   - grep meta.menu_key di router/index.ts
   - psql check: SELECT menu_key FROM isf_auth.menu WHERE menu_key LIKE '...'

3. @nuwis-security-reviewer — security review fitur "{ARGUMEN}":
   - Lingkup: file di docs/todos/*-{ARGUMEN}/plan.md
   - Gunakan .agents/skills/nuwis-skill-security-review/SKILL.md

4. Tampilkan instruksi menjalankan E2E:
   ```bash
   bash testing/e2e-{ARGUMEN}.sh
   ```

5. Tampilkan summary:
   - Field coverage: X/Y fields
   - Role coverage: roles yang ada vs yang dibutuhkan
   - Discriminators: covered / missing
   - Security: PASS / N HIGH, M MEDIUM
   - Recommended actions untuk setiap gap
