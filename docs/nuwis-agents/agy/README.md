# nuwis-* untuk Antigravity (AGY)

Adaptasi `../claude/` ke sistem kustomisasi Antigravity.
Codex dan AGY memakai entry point bersama di `.agents/skills/` yang
merujuk langsung sumber kanonik Claude. Installer AGY menjalankan
`../sync.py --target shared` untuk mencegah perbedaan antarplatform.

## Pemetaan Claude → AGY

| Claude Code | AGY | Lokasi di folder ini → hasil install |
|---|---|---|
| `.claude/skills/nuwis-skill-*.md` | **Skill** (frontmatter `name`/`description`) | `skills/<name>/SKILL.md` (referensi hasil konversi; runtime memakai skill bersama) |
| `.claude/agents/nuwis-*.md` (subagent, `model:`) | **Skill role playbook** + `invoke_subagent(TypeName="self", Model=...)` | `agents/<name>/SKILL.md` (referensi hasil konversi; runtime memakai skill bersama) |
| `.claude/commands/nuwis-*.md` (slash command) | **Skill pipeline** `nuwis-cmd-*`, trigger: teks `nuwis-migrate ...` | `commands/<name>/SKILL.md` (referensi hasil konversi; runtime memakai skill bersama) |
| `CLAUDE.md` | **Rule** `GEMINI.md` (maks 24 KB; menunjuk ke CLAUDE.md untuk detail) | `GEMINI.md.template` → `GEMINI.md` |
| `model: sonnet / opus / haiku` | `Model: inherit / pro / flash` | — |

Kenapa semuanya jadi skill: AGY hanya mengenali rules, skills, plugins, hooks, dan MCP.
Subagent dibuat saat runtime (`invoke_subagent` / `define_subagent`), dan slash command
kustom tidak tersedia. Skill dimuat bertahap (hanya nama + deskripsi masuk konteks),
jadi 30 skill NUWIS (10 knowledge + 13 role + 7 command) dimuat sesuai kebutuhan.

## Install

```bash
bash docs/nuwis-agents/agy/install.sh            # sinkronkan shared skills; pasang GEMINI.md jika belum ada
bash docs/nuwis-agents/agy/install.sh --update   # perbarui juga GEMINI.md
bash docs/nuwis-agents/agy/install.sh --regen --update  # sinkron ulang dari ../claude lalu pasang
bash docs/nuwis-agents/agy/install.sh --dry-run
```

Mulai sesi `agy` baru setelah install.

## Cara Pakai

```
nuwis-build MuzakkiPage --type=crud --portal=zakat
nuwis-migrate KasHarian --portal=zakat
nuwis-verify kas-harian
Buat halaman FundCollectionListView untuk portal zakat   ← otomatis memakai nuwis-skill-vue-isf
```

## File

| File | Keterangan |
|---|---|
| `convert.py` | Generator: `../claude/` → `skills/`, `agents/`, `commands/` (path `.claude/` ditulis ulang, `$ARGUMENTS` → `{ARGUMEN}`, adapter AGY ditambahkan) |
| `install.sh` | Menjalankan sinkronisasi bersama dan memasang `GEMINI.md` |
| `GEMINI.md.template` | Rule proyek untuk AGY |

> [!NOTE]
> Sumber kebenaran tetap `../claude/`. Edit di sana lalu jalankan `--regen --update`.
> Jangan edit langsung `skills/`, `agents/`, dan `commands/` di folder ini, karena akan tertimpa saat regen.
