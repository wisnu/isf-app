# isf-app ZISWAF — Agent Instructions (Antigravity / AGY)

> Di-generate dari `docs/nuwis-agents/agy/GEMINI.md.template` lewat `install.sh`.
> Detail lengkap konvensi proyek ada di `CLAUDE.md` (baca jika butuh detail; tidak di-inline karena > 24 KB).

## Project Context

**App**: isf-app — ZISWAF Platform (Zakat + Wakaf)
**Services**: web-vue (Vue 3), bff-api (BFF), api-python (business logic), report-api (laporan)

| Portal | Business DB (dev / prod) | Auth DB (dev / prod) | Web  | BFF  |
|--------|-----------------------------|------------------------|------|------|
| Zakat  | `mziss_laz_dev` / `mziss_laz` | `isf_auth_zakat_dev` / `isf_auth_zakat` | 5173 | 7000 |
| Wakaf  | `mziss_wakaf`               | `isf_auth_wakaf`       | 5174 | 7001 |

Kredensial & DSN DB ada di `infra/.env` (gitignored, baca runtime tanpa echo/log — detail di `.agents/rules/dev-environment.md`).
Frontend ONLY calls bff-api (`VITE_API_BASE_URL`). Never call api-python/report-api directly.

## Non-Negotiable Rules

1. **Pagination on top** — `<TablePagination>` / `<Paginator>` standalone above table, default 25 rows
2. **TypeScript + `<script setup lang="ts">`** — no Options API, no `.js` in `src/`
3. **API via `shared/api/client.ts` only** — `GET()/POST()/blob()`; never raw `fetch()`/axios
4. **Dates** — `DateField.vue` for input (v-model = ISO), `dmy()` / `dmyShort()` from `shared/utils/date.ts` for display
5. **Report pages** — NO data on mount; fetch only when user clicks "Tampilkan"
6. **Menu keys** — all in `shared/constants/menu-keys.ts`; every route in `modules/{domain}/routes.ts` needs `meta.menu_key` (typed by `types/router.d.ts`, no `as MenuKey`)
7. **Async feedback** — `loading=true` → success toast → error toast → `finally` reset loading
8. **Role UI via `v-if`** — `usePermission()` / `auth.hasMenu()`; never CSS `display:none`
9. **Existing components first** — check `shared/components/` (`Button`, `Input`, `Select`, `AmountInput`, `DateField`, `SearchSelect`, `Modal`, `TablePagination`) before creating new
10. **Portal isolation** — never cross-apply zakat seed/migration to wakaf (dev experiments → `mziss_laz_dev` / `isf_auth_zakat_dev`)
11. **Naming English** — folder, route, API path, JSON field, menu_key in English; Bahasa Indonesia hanya untuk teks UI
12. **Theme tokens & dark mode** — pakai `bg-surface`, `text-foreground`/`text-muted`, `border-border`, `text-2xs` (11px), no raw `zinc/slate/bg-white`/`text-[Npx]`/inline `style=""`; verifikasi `node scripts/codemod-visual-tokens.mjs --check`

## nuwis-* di AGY

Semua terpasang sebagai skill di `.agents/skills/<nama>/SKILL.md` (AGY tidak punya
file-based agent / slash command kustom).

### 1. Knowledge skills — baca sebelum menulis kode di layer terkait

| Skill | Kapan |
|---|---|
| `nuwis-skill-vue-isf` | Vue page/component (apps_*/web-vue) |
| `nuwis-skill-fastapi-isf` | api-python / report-api module |
| `nuwis-skill-bff-proxy` | BFF routes |
| `nuwis-skill-pg-migration` | DB migration / DWH view |
| `nuwis-skill-seed-sql` | Seed menu + role_menu_permission |
| `nuwis-skill-e2e-script` | `testing/api-e2e/e2e-*.sh` |
| `nuwis-skill-parity-check` | Validasi legacy vs baru |
| `nuwis-skill-security-review` | Security review diff / PR / fitur |
| `nuwis-skill-daf-reader` | Baca legacy DAF (`docs/legacy-apps/`) |
| `nuwis-skill-mkdocs-isf` | Dokumentasi MkDocs |

### 2. Role agents — jalankan sebagai subagent

Delegasi dengan:
```
invoke_subagent(TypeName="self", Model=<model>, Role="<nuwis-role>",
  Prompt="Baca .agents/skills/<nuwis-role>/SKILL.md dan jalankan peran tersebut. Input: <handoff>. Laporkan hasil + file yang diubah.")
```

| Role | Model AGY | Fungsi |
|---|---|---|
| `nuwis-architect` | `inherit` | Orkestrator: klasifikasi, specs.md + plan.md, koordinasi builder |
| `nuwis-legacy-reader` | `inherit` (`pro` jika >5 dialog / akuntansi) | Analisis legacy → MIGRATION_ANALYSIS |
| `nuwis-schema-analyst` | `inherit` | Analisis schema DB / DWH |
| `nuwis-validator` | `inherit` | Parity check & gap report |
| `nuwis-security-reviewer` | `inherit` | Security review read-only (authz, SQLi, log sensitif) |
| `nuwis-db-migrator` | `flash` | Migration DDL / DWH view |
| `nuwis-python-builder` | `flash` | Modul api-python |
| `nuwis-bff-builder` | `flash` | Route BFF |
| `nuwis-seed-gen` | `flash` | Seed menu + role_menu_permission |
| `nuwis-ui-builder` | `flash` | Halaman Vue |
| `nuwis-test-gen` | `flash` | E2E script |
| `nuwis-doc-gen` | `flash` | specs/plan/dokumentasi |
| `nuwis-userguide` | `flash` | Panduan pengguna MkDocs |

Aturan handoff: menu_key dikonfirmasi di seed dan endpoint dikonfirmasi di BFF
**sebelum** handoff ke `nuwis-ui-builder`; DISCRIMINATORS dari MIGRATION_ANALYSIS
wajib diteruskan ke `nuwis-python-builder`. Layer tanpa dependency boleh paralel
(beberapa `invoke_subagent` sekaligus).

### 3. Pipelines — pengganti slash command Claude

User cukup menulis trigger-nya (tanpa `/`), lalu baca skill pipeline terkait:

| Trigger | Skill | Fungsi |
|---|---|---|
| `nuwis-analyze <modul>` | `nuwis-cmd-analyze` | Analisis legacy saja |
| `nuwis-migrate <modul> [--portal=]` | `nuwis-cmd-migrate` | Full pipeline migrasi legacy |
| `nuwis-build <fitur> [--type=] [--portal=]` | `nuwis-cmd-build` | Fitur baru dari specs |
| `nuwis-verify <slug>` | `nuwis-cmd-verify` | Parity + 3-way consistency + security |
| `nuwis-security [slug\|pr=N]` | `nuwis-cmd-security` | Security review |
| `nuwis-doc <slug>` | `nuwis-cmd-doc` | Generate dokumentasi |
| `nuwis-userguide <modul>` | `nuwis-cmd-userguide` | Panduan pengguna |

Selalu berhenti di titik "TUNGGU KONFIRMASI" (setelah specs + plan) sebelum implementasi.

## Commit Convention

Format: `[TAG] type(scope): subject`
- Active tags: UX, DASHBOARD, PENYALURAN, ETL, DWH, DOCS, RECOVERY, AUTH-PG
- Type: feat / fix / chore / docs / refactor
