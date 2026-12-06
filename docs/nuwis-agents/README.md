# nuwis-* Agent & Skill System
## isf-app ZISWAF — Multi-Platform AI Automation Kit

Sistem `nuwis-*` menyediakan agent/skill specs untuk build fitur isf-app secara
otonom. Tersedia untuk empat platform AI CLI:

```
docs/nuwis-agents/
├── claude/          ← Claude Code (Anthropic) — full multi-agent support
├── agy/             ← Antigravity (AGY) — 30 skills (.agents/skills/) + GEMINI.md
├── codex/           ← OpenAI Codex CLI — single-context, AGENTS.md
└── gemini/          ← Gemini CLI — activate_skill pattern, GEMINI.md
```

---

## Platform Comparison

| Fitur | Claude Code | Antigravity (AGY) | Codex CLI | Gemini CLI |
|---|---|---|---|---|
| Multi-agent / parallel | ✅ Agent + Workflow tools | ✅ `invoke_subagent` + `run_workflow` | ❌ Sequential only | ⚠️ Limited |
| Skill on-demand | ✅ `Skill` tool | ✅ `.agents/skills/*/SKILL.md` | ❌ Embed ke AGENTS.md | ✅ `activate_skill` |
| Model routing per-agent | ✅ frontmatter `model:` | ✅ `Model=inherit/pro/flash` | ❌ Satu model/sesi | ❌ Satu model/sesi |
| Slash commands | ✅ `.claude/commands/` | ⚠️ Skill pipeline `nuwis-cmd-*` | ❌ Prompt template | ⚠️ Berbeda format |
| Entry point | `CLAUDE.md` | `GEMINI.md` | `AGENTS.md` | `GEMINI.md` |
| Install dir | `.claude/` | `.agents/skills/` | project root | `.gemini/` |

---

## Install

### Claude Code
```bash
bash docs/nuwis-agents/claude/install.sh
# Opsional: --update (overwrite), --dry-run
```
Files di-copy ke `.claude/agents/`, `.claude/skills/`, `.claude/commands/`.
Restart Claude Code session setelah install.

### Antigravity (AGY)
```bash
bash docs/nuwis-agents/agy/install.sh --regen --update
```
Sinkron dari `claude/`, lalu install 30 skills ke `.agents/skills/` + `GEMINI.md`.

### Codex CLI
```bash
bash docs/nuwis-agents/codex/install.sh
# Opsional: --refs-only (AGENTS.md lebih kecil, pakai @file refs)
```
Generates `AGENTS.md` di project root — dibaca otomatis oleh Codex setiap sesi.

### Gemini CLI
```bash
bash docs/nuwis-agents/gemini/install.sh
# Opsional: --update
```
Copy `GEMINI.md` ke project root + skills ke `.gemini/skills/`.

---

## Cara Pakai

### Claude Code — Slash Commands
```
/nuwis-analyze KasHarian        ← analisis legacy
/nuwis-migrate PenerimaanAmil   ← full pipeline migrasi
/nuwis-build MuzakkiPage        ← fitur baru
/nuwis-verify                   ← E2E + parity check
/nuwis-doc                      ← generate docs
```

### Antigravity (AGY)
```bash
bash docs/nuwis-agents/agy/install.sh --regen --update
```
Sinkron dari `claude/`, lalu install 30 skills ke `.agents/skills/` + `GEMINI.md`.

### Codex CLI — Natural language
```bash
codex "Build fitur Muzakki CRUD untuk portal zakat, ikuti workflow nuwis-architect"
codex "Migrasi modul KasHarian dari docs/legacy-apps/"
```

### Gemini CLI — activate_skill pattern
```
activate_skill("nuwis-vue-isf")
Buat halaman MuzakkiPage untuk portal zakat
```

---

## Folder Detail

- [`claude/`](claude/README.md) — Full nuwis-* system untuk Claude Code: agents, skills, commands, model routing
- [`agy/`](agy/README.md) — Adapter Antigravity (AGY): generator `convert.py`, 30 skills, `GEMINI.md.template`
- [`codex/`](codex/COMPAT.md) — AGENTS.md template + install script + analisis kompatibilitas
- [`gemini/`](gemini/README.md) — GEMINI.md template + adapted skills + install script
