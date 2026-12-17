#!/usr/bin/env python3
"""convert.py — Generate nuwis-* untuk Antigravity (AGY) dari sumber ../claude/.

Hasil (di folder ini):
  skills/<nuwis-skill-*>/SKILL.md   ← dari claude/skills/*.md   (knowledge/konvensi)
  agents/<nuwis-*>/SKILL.md         ← dari claude/agents/*.md   (role playbook subagent)
  commands/<nuwis-cmd-*>/SKILL.md   ← dari claude/commands/*.md (pipeline orkestrasi)

AGY tidak punya file-based agent / slash command kustom, jadi ketiganya dipasang
sebagai SKILL (format .agents/skills/<name>/SKILL.md). Agent dijalankan via
`invoke_subagent` (TypeName "self") yang diminta membaca SKILL.md role-nya.

Usage: python3 docs/nuwis-agents/agy/convert.py
"""
from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent / "claude"

# Claude model → AGY invoke_subagent Model
MODEL_MAP = {"sonnet": "inherit", "opus": "pro", "haiku": "flash"}

SKILL_DESC = {
    "nuwis-skill-vue-isf": "Konvensi Vue 3 spesifik isf-app (pagination di atas, DateField, dmy()/dmyShort(), shared/api/client.ts, menu_key, theme tokens/dark mode, naming English, PrimeVue unstyled, Tailwind 4, Lucide). Gunakan sebelum menulis/mengubah halaman atau komponen Vue di apps_*/web-vue. Override panduan Vue generik.",
    "nuwis-skill-fastapi-isf": "Pola FastAPI untuk modul api-python / report-api isf-app (router, service, schema, naming English, query DB, scope_branch, safe_error, require_actor). Gunakan sebelum menulis atau mengubah modul di apps_{portal}/api-python/app/modules/.",
    "nuwis-skill-bff-proxy": "Pola route BFF-API isf-app (require_menu(menu_key, action), session_ctx, proxy internal_client ke api-python/report-api, CSRF, read_upload, stream_report_export, naming English). Gunakan sebelum menulis atau mengubah apps_{portal}/bff-api/app/modules/.",
    "nuwis-skill-pg-migration": "Pola migration PostgreSQL isf-app (infra/db/migrations/V{NNN}__*.sql, DWH view dwh.v_*, naming English). Gunakan sebelum menulis DDL, migration, atau DWH view.",
    "nuwis-skill-seed-sql": "Pola seed SQL menu + role_menu_permission isf-app (menu_key English dotted, 3-way consistency menu-keys.ts/routes.ts/seed). Gunakan sebelum menulis infra/db/migrations/seed/*.sql.",
    "nuwis-skill-e2e-script": "Pola E2E smoke test curl-based isf-app (testing/api-e2e/e2e-{slug}.sh, login, CRUD coverage). Gunakan sebelum menulis atau mengubah script E2E.",
    "nuwis-skill-parity-check": "Metodologi validasi parity legacy DAF vs isf-app (field, role, discriminator coverage, parity report). Gunakan saat memvalidasi hasil migrasi modul legacy.",
    "nuwis-skill-daf-reader": "Panduan membaca kode legacy DAF Python 2/Jython (.mnu/.svr/.dfr) di docs/legacy-apps/ dan mengekstrak business logic menjadi MIGRATION_ANALYSIS. Gunakan saat menganalisis modul legacy untuk migrasi.",
    "nuwis-skill-security-review": "Metodologi security review isf-app (diadaptasi dari anthropics/claude-code-security-review): checklist require_menu, resolve_branch/branch_scope, IDOR, SQL param $n, maker-checker otorisasi, secret/PII di log & audit_log, v-html, filter false positive, confidence >= 8. Gunakan saat me-review diff/PR/fitur dari sisi keamanan.",
    "nuwis-skill-mkdocs-isf": "Template MkDocs panduan pengguna isf-app ZISWAF (docs/panduan/mkdocs.yml, struktur halaman, screenshot). Gunakan saat menulis atau memperbarui dokumentasi user guide MkDocs.",
}

COMMAND_DESC_SUFFIX = (
    ". Pipeline orkestrasi nuwis-* (pengganti slash command Claude). Gunakan ketika user "
    "menulis \"{trigger} ...\" atau meminta alur ini."
)


def rewrite_paths(text: str) -> str:
    text = re.sub(
        r"\.claude/skills/(nuwis-skill-[a-z0-9-]+)\.md",
        r".agents/skills/\1/SKILL.md",
        text,
    )
    text = re.sub(
        r"\.claude/agents/(nuwis-[a-z0-9-]+)\.md",
        r".agents/skills/\1/SKILL.md",
        text,
    )
    text = re.sub(
        r"\.claude/rules/([a-z0-9-]+)\.md",
        r".agents/rules/\1.md",
        text,
    )
    return text


def split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    fm_raw = text[3:end].strip("\n")
    body = text[end + 4 :].lstrip("\n")
    fm: dict[str, str] = {}
    key = None
    for line in fm_raw.splitlines():
        m = re.match(r"^([a-zA-Z_]+):\s*(.*)$", line)
        if m:
            key = m.group(1)
            val = m.group(2).strip()
            fm[key] = "" if val in (">", "|", ">-", "|-") else val.strip('"')
        elif key:
            fm[key] = (fm[key] + " " + line.strip()).strip()
    return fm, body


def yaml_desc(desc: str) -> str:
    desc = " ".join(desc.split())
    return "description: >-\n  " + desc.replace("\n", " ")


def write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(f"  ✓ {path.relative_to(HERE)}")


def convert_skills() -> list[str]:
    names = []
    for src in sorted((SRC / "skills").glob("nuwis-skill-*.md")):
        name = src.stem
        _, body = split_frontmatter(src.read_text(encoding="utf-8"))
        desc = SKILL_DESC.get(name, f"Skill {name} untuk isf-app.")
        out = f"---\nname: {name}\n{yaml_desc(desc)}\n---\n\n{rewrite_paths(body)}"
        write(HERE / "skills" / name / "SKILL.md", out)
        names.append(name)
    return names


def agent_preamble(name: str, claude_model: str) -> str:
    agy_model = MODEL_MAP.get(claude_model, "inherit")
    return f"""> **AGY adapter — role `{name}`**
> Di Claude Code ini adalah subagent (model `{claude_model}`). Di Antigravity dipakai dengan dua cara:
> 1. **Langsung** — agent utama membaca file ini dan menjalankan peran di bawah.
> 2. **Delegasi** (disarankan untuk pipeline / paralel):
>    `invoke_subagent(TypeName="self", Model="{agy_model}", Role="{name}",
>    Prompt="Baca .agents/skills/{name}/SKILL.md dan jalankan peran tersebut. Input: <handoff>. Laporkan hasil + daftar file yang diubah.")`
> Skill pendukung `nuwis-skill-*` dibaca dari `.agents/skills/<nama>/SKILL.md`.
> Model routing: sonnet→`inherit`, opus→`pro`, haiku→`flash`.

"""


def convert_agents() -> list[tuple[str, str]]:
    out_list = []
    for src in sorted((SRC / "agents").glob("nuwis-*.md")):
        fm, body = split_frontmatter(src.read_text(encoding="utf-8"))
        name = fm.get("name", src.stem)
        model = fm.get("model", "sonnet")
        desc = fm.get("description", name)
        desc += f" (Role playbook subagent AGY; model disarankan: {MODEL_MAP.get(model, 'inherit')}.)"
        out = (
            f"---\nname: {name}\n{yaml_desc(desc)}\n---\n\n"
            + agent_preamble(name, model)
            + rewrite_paths(body)
        )
        write(HERE / "agents" / name / "SKILL.md", out)
        out_list.append((name, model))
    return out_list


COMMAND_PREAMBLE = """> **AGY adapter — pipeline `{trigger}`**
> AGY tidak mendukung slash command kustom. Skill ini aktif saat user menulis
> `{trigger} <argumen>` atau meminta alur yang sama. Cara membaca langkah di bawah:
> - `{{ARGUMEN}}` = argumen dari permintaan user (nama modul/fitur, `--portal=`, `--type=`).
> - `@nuwis-X` = delegasikan ke subagent: `invoke_subagent(TypeName="self", Model=<lihat frontmatter role>,
>   Role="nuwis-X", Prompt="Baca .agents/skills/nuwis-X/SKILL.md ... <handoff>")`, atau kerjakan
>   langsung setelah membaca SKILL.md tersebut bila tugasnya kecil.
> - `[PARALEL]` = panggil beberapa `invoke_subagent` sekaligus (atau `run_workflow` untuk banyak modul).
> - "TUNGGU KONFIRMASI" = berhenti dan minta persetujuan user sebelum lanjut.
> - Portal zakat dan wakaf diproses terpisah — jangan cross-apply.

"""


def convert_commands() -> list[str]:
    names = []
    for src in sorted((SRC / "commands").glob("nuwis-*.md")):
        fm, body = split_frontmatter(src.read_text(encoding="utf-8"))
        base = src.stem  # nuwis-migrate
        name = base.replace("nuwis-", "nuwis-cmd-", 1)
        desc = fm.get("description", base).replace("/" + base, base)
        desc += COMMAND_DESC_SUFFIX.format(trigger=base)
        body = rewrite_paths(body).replace("$ARGUMENTS", "{ARGUMEN}")
        out = (
            f"---\nname: {name}\n{yaml_desc(desc)}\n---\n\n"
            + COMMAND_PREAMBLE.format(trigger=base)
            + body
        )
        write(HERE / "commands" / name / "SKILL.md", out)
        names.append(name)
    return names


def main() -> None:
    print(f"nuwis-* → AGY  (source: {SRC})")
    print("── skills ──");   convert_skills()
    print("── agents ──");   convert_agents()
    print("── commands ──"); convert_commands()
    print("✓ selesai. Pasang dengan: bash docs/nuwis-agents/agy/install.sh")


if __name__ == "__main__":
    main()
