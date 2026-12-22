#!/usr/bin/env python3
"""Install NUWIS from the canonical Claude specs, with shared Codex/AGY skills."""
from __future__ import annotations

import argparse
import runpy
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SOURCE = HERE / 'claude'

# Reuse the existing lightweight frontmatter parser and discovery descriptions.
# The generated AGY skill bodies are deliberately not an input.
adapter = runpy.run_path(str(HERE / 'agy' / 'convert.py'))
split_frontmatter = adapter['split_frontmatter']
skill_descriptions = adapter['SKILL_DESC']

SUPPORTING_SKILLS = {
    'vue-primevue-zakat-ui': 'Konvensi UI Vue, PrimeVue unstyled, Tailwind dan reka-ui untuk isf-app. Gunakan pada tugas frontend.',
    'ui-ux-pro-max': 'Referensi desain UI/UX untuk review aksesibilitas, pola interaksi, tabel, chart dan layout isf-app; gunakan token desain proyek.',
    'senior-architect': 'Referensi desain arsitektur, dependency analysis dan trade-off teknis ketika diperlukan.',
    'run-isf-app': 'Jalankan atau verifikasi aplikasi lokal Zakat, termasuk smoke test dan browser UI bila diminta.',
}


def render_skill(name: str, description: str, instructions: str) -> str:
    description = ' '.join(description.replace('<', '').replace('>', '').split())
    return f"""---
name: {name}
description: >-
  {description}
---

{instructions.strip()}
"""


def shared_skills() -> dict[Path, str]:
    files: dict[Path, str] = {}
    for group in ('skills', 'agents', 'commands'):
        for source in sorted((SOURCE / group).glob('nuwis-*.md')):
            frontmatter, _ = split_frontmatter(source.read_text(encoding='utf-8'))
            name = source.stem
            reference = source.relative_to(ROOT).as_posix()
            if group == 'skills':
                description = frontmatter.get('description') or skill_descriptions.get(name, f'Konvensi domain {name} untuk isf-app.')
                instructions = f"""Baca sumber NUWIS kanonik berikut sebelum mengerjakan tugas terkait:

- `{reference}`

Terapkan konvensi domain sesuai portal dan ruang lingkup tugas. Jika sumber
menyebut skill atau agent Claude, gunakan playbook kanonik yang sesuai melalui
`.agents/skills/<nama>/SKILL.md`. Instruksi proyek bersama ada di `AGENTS.md` dan
`CLAUDE.md` (atau `GEMINI.md` untuk AGY)."""
            elif group == 'agents':
                tier = frontmatter.get('model', 'sonnet')
                description = frontmatter.get('description', name)
                instructions = f"""Baca role kanonik `{reference}` dan skill pendukung
yang relevan dari `docs/nuwis-agents/claude/skills/`.

Tier Claude dalam sumber ini: `{tier}`. Ikuti strategi risiko dan eskalasi di
`docs/nuwis-agents/claude/MODEL-ROUTING.md`, serta aturan eksekusi platform
di `AGENTS.md` (Codex) atau `GEMINI.md` (AGY).

Jalankan role tersebut langsung atau delegasikan bila tugas mengizinkan. Untuk
handoff, sertakan portal, ruang lingkup file, dependensi, hasil yang diminta,
dan verifikasi. Agent utama mengintegrasikan hasil dan memastikan tugas selesai."""
            else:
                trigger = name
                name = name.replace('nuwis-', 'nuwis-cmd-', 1)
                description = frontmatter.get('description', trigger).replace('/' + trigger, trigger)
                description += ' Jalankan pipeline ketika user meminta command atau alur yang bersesuaian.'
                instructions = f"""Baca workflow kanonik `{reference}` dan ikuti langkahnya
sesuai permintaan pengguna.

- Ganti `$ARGUMENTS` dengan nama fitur/modul dan opsi yang diberikan user.
- `@nuwis-*` merujuk role di `docs/nuwis-agents/claude/agents/` yang dapat
  dijalankan melalui skill dengan nama sama.
- Gunakan aturan delegasi dan model platform di `AGENTS.md` (Codex) atau
  `GEMINI.md` (AGY). Kerjakan langkah berdependensi berurutan; jalankan
  langkah independen secara paralel jika diizinkan dan bermanfaat.
- Persetujuan yang sudah diberikan user berlaku untuk langkah terkait.
- Pisahkan pekerjaan portal Zakat dan Wakaf sesuai sumber."""
            files[ROOT / '.agents' / 'skills' / name / 'SKILL.md'] = render_skill(name, description, instructions)

    # Supporting project/vendor skills remain at their tracked installation
    # paths. Reference them in place rather than duplicating their scripts/data.
    for name, description in SUPPORTING_SKILLS.items():
        source = ROOT / '.claude' / 'skills' / name / 'SKILL.md'
        if not source.is_file():
            raise FileNotFoundError(source)
        extra = ''
        if name == 'run-isf-app':
            extra = '\nGunakan tool browser yang tersedia atau skrip pengujian lokal. Sesuaikan runtime dengan host aktual.'
        elif name == 'ui-ux-pro-max':
            extra = '\nGunakan sebagai referensi; pertahankan token, font, dan pola UI isf-app.'
        instructions = f"""Baca `{source.relative_to(ROOT).as_posix()}` dan gunakan resource
pendukung dari folder sumber yang sama. Sesuaikan contoh tool Claude dengan
tool yang tersedia pada platform aktif.{extra}"""
        files[ROOT / '.agents' / 'skills' / name / 'SKILL.md'] = render_skill(name, description, instructions)
    return files


def claude_files() -> dict[Path, str]:
    files = {}
    for group in ('skills', 'agents', 'commands'):
        for source in sorted((SOURCE / group).glob('nuwis-*.md')):
            files[ROOT / '.claude' / group / source.name] = source.read_text(encoding='utf-8')
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', choices=('all', 'claude', 'shared'), default='all',
                        help='shared = .agents/skills, untuk Codex dan AGY')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true', help='exit 1 jika ada file hilang/berbeda')
    mode.add_argument('--dry-run', action='store_true', help='tampilkan perubahan tanpa menulis')
    args = parser.parse_args()
    files = {}
    if args.target in ('all', 'claude'):
        files.update(claude_files())
    if args.target in ('all', 'shared'):
        files.update(shared_skills())

    changed = 0
    for path, content in files.items():
        if path.is_file() and path.read_text(encoding='utf-8') == content:
            continue
        changed += 1
        print(f'{"DRIFT" if args.check else "UPDATE"} {path.relative_to(ROOT)}')
        if not args.check and not args.dry_run:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding='utf-8')
    print(f'{len(files) - changed}/{len(files)} file sudah sinkron; {changed} perubahan.')
    return int(args.check and changed > 0)


if __name__ == '__main__':
    raise SystemExit(main())
