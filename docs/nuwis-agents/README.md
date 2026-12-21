# nuwis-* Agent & Skill System

NUWIS menyediakan domain skills, role agent dan workflow untuk isf-app ZISWAF
(Portal Zakat dan Wakaf).

## Sumber kanonik

`docs/nuwis-agents/claude/` merupakan satu-satunya sumber konten NUWIS.
Edit spesifikasi di sana, lalu jalankan sinkronisasi. Codex dan Antigravity
membaca entry point yang sama di `.agents/skills/`, yang merujuk langsung
file kanonik. Claude Code memakai salinan dari sumber tersebut di `.claude/`.

```text
docs/nuwis-agents/
├── claude/       # sumber kanonik: 10 skills, 13 agents, 7 commands
├── sync.py       # installer dan pemeriksaan sinkronisasi bersama
├── agy/          # adapter GEMINI.md dan referensi konversi AGY
└── gemini/       # adapter Gemini CLI
AGENTS.md         # petunjuk proyek untuk Codex
CLAUDE.md         # konvensi proyek bersama dan panduan Claude Code
.agents/skills/   # entry point Codex + AGY (hasil sync)
.claude/          # salinan NUWIS untuk Claude Code (hasil sync)
```

Empat skill pendukung (`vue-primevue-zakat-ui`, `ui-ux-pro-max`,
`senior-architect`, `run-isf-app`) mempunyai resource sendiri di
`.claude/skills/`. Skill bersama merujuk resource tersebut tanpa menduplikasi
konten vendor atau proyek.

## Sinkronisasi

Dari root repository:

```bash
python3 docs/nuwis-agents/sync.py              # perbarui Claude dan Codex/AGY
python3 docs/nuwis-agents/sync.py --check      # exit 1 jika ada file berbeda/hilang
python3 docs/nuwis-agents/sync.py --dry-run    # preview perubahan
python3 docs/nuwis-agents/sync.py --target shared
python3 docs/nuwis-agents/sync.py --target claude
```

Mulai sesi AI baru setelah instalasi agar katalog skill terbaru tersedia.
Konten kanonik yang dirujuk wrapper langsung terbaca ketika skill digunakan.

Untuk AGY yang memerlukan `GEMINI.md`:
```bash
bash docs/nuwis-agents/agy/install.sh --update
```

Untuk Gemini CLI:
```bash
bash docs/nuwis-agents/gemini/install.sh --update
```

Installer Claude lama tetap tersedia di `claude/install.sh`.

## Cara pakai

| Workflow | Claude Code | Codex / AGY |
|---|---|---|
| Analisis | `/nuwis-analyze KasHarian` | `nuwis-analyze KasHarian` |
| Migrasi | `/nuwis-migrate PenerimaanAmil` | `nuwis-migrate PenerimaanAmil` |
| Build | `/nuwis-build MuzakkiPage` | `nuwis-build MuzakkiPage` |
| Verifikasi | `/nuwis-verify` | `nuwis-verify` |
| Dokumentasi | `/nuwis-doc` | `nuwis-doc` |

Codex juga menerima permintaan natural language dan skill `$nuwis-cmd-*`.
Role/command Claude dibaca dari sumber yang sama, dengan eksekusi dan
pemilihan model mengikuti platform aktif. Lihat [model routing](claude/MODEL-ROUTING.md)
dan [AGENTS.md](../../AGENTS.md).

## Folder detail

- [Claude](claude/README.md) — spesifikasi kanonik dan runbook.
- [AGY](agy/README.md) — adapter Antigravity.
- [Gemini](gemini/README.md) — adapter Gemini CLI.
