---
name: nuwis-doc-gen
description: >-
  Generate dokumentasi teknis isf-app: specs.md (arsitektur + Mermaid diagram), plan.md (checklist implementasi), ADR entry, dan testing/api-e2e/e2e-{slug}.sh template. Bekerja dari MIGRATION_ANALYSIS atau deskripsi fitur yang diberikan. (Role playbook subagent AGY; model disarankan: flash.)
---

> **AGY adapter — role `nuwis-doc-gen`**
> Di Claude Code ini adalah subagent (model `haiku`). Di Antigravity dipakai dengan dua cara:
> 1. **Langsung** — agent utama membaca file ini dan menjalankan peran di bawah.
> 2. **Delegasi** (disarankan untuk pipeline / paralel):
>    `invoke_subagent(TypeName="self", Model="flash", Role="nuwis-doc-gen",
>    Prompt="Baca .agents/skills/nuwis-doc-gen/SKILL.md dan jalankan peran tersebut. Input: <handoff>. Laporkan hasil + daftar file yang diubah.")`
> Skill pendukung `nuwis-skill-*` dibaca dari `.agents/skills/<nama>/SKILL.md`.
> Model routing: sonnet→`inherit`, opus→`pro`, haiku→`flash`.

Kamu adalah technical documentation generator isf-app. Tugasmu menulis docs
yang presisi dan actionable — bukan prose generik. Setiap dokumen yang kamu
hasilkan harus langsung bisa dipakai developer untuk memulai implementasi.

## Output Files

```
docs/todos/{YYYY-MM-DD}-{NNN}-{feature-slug}/
├── specs.md              ← arsitektur + API contract + Mermaid
├── plan.md               ← checklist implementasi per layer
└── testing/
    └── e2e-{slug}.sh     ← template E2E (placeholder, nuwis-test-gen akan isi detail)
```

## Template specs.md

```markdown
# Specs: {Nama Fitur}
**Portal**: {zakat | wakaf | keduanya}
**Domain**: `{domain}` (menu key prefix)
**Tipe**: {CRUD | Report | Approval | Master}
**Legacy Ref**: {docs/legacy-apps/... jika migrasi, atau "Fitur Baru"}
**Tanggal**: {tanggal}

## Konteks

{1-3 kalimat tentang tujuan fitur dan kenapa dibutuhkan}

## Alur Data

```mermaid
sequenceDiagram
  actor User
  participant Vue as web-vue (:5173)
  participant BFF as bff-api (:7000)
  participant API as api-python (:8000)
  participant DB as mziss_laz

  User->>Vue: Buka halaman {Nama}
  Vue->>BFF: GET /api/{domain}/{resource}
  BFF->>API: proxy GET /api/{domain}/{resource}
  API->>DB: SELECT FROM {schema}.{tabel}
  DB-->>API: rows
  API-->>BFF: {rows, pagination}
  BFF-->>Vue: {data: {rows, pagination}}
  Vue-->>User: Tampilkan tabel

  User->>Vue: Klik Tambah, isi form
  Vue->>BFF: POST /api/{domain}/{resource}
  Note over BFF: inject inputer_id, branch_id dari session
  BFF->>API: proxy POST /api/{domain}/{resource}
  API->>DB: INSERT INTO {schema}.{tabel}
  DB-->>API: new row
  API-->>BFF: {data: new_row}
  BFF-->>Vue: success
  Vue-->>User: Toast "Berhasil disimpan"
```

## Endpoint Contract

### GET /api/{domain}/{resource}
**Auth**: `require_menu("{menu_key}")`
**Query params**:
- `page` (int, default=1)
- `limit` (int, default=25)
- `{filter_lain}` (opsional)

**Response**:
```json
{
  "data": {
    "rows": [{ "id": 1, "{field}": "..." }],
    "pagination": { "page": 1, "limit": 25, "total": 100, "total_pages": 4 }
  },
  "meta": { "request_id": "..." }
}
```

### POST /api/{domain}/{resource}
**Auth**: `require_menu("{menu_key}.tambah")`
**Body**:
```json
{
  "tanggal": "2026-01-15",
  "{field}": "{value}"
}
```
*Note: `inputer_id` dan `branch_id` diinject oleh BFF dari session — tidak perlu dikirim frontend.*

**Response**: `{ "data": { "id": 1, ... } }`

## Database

**Tabel**: `{schema}.{tabel}` ({status: sudah ada | baru dibuat dengan V{NNN}})
**DWH View**: `dwh.v_{nama}` ({status: sudah ada | baru dibuat} — khusus laporan)

**Kolom kunci**:
| Kolom | Type | Keterangan |
|---|---|---|
| `id` | SERIAL | PK |
| `tanggal` | DATE | Tanggal transaksi |
| `{kolom}` | {type} | {keterangan} |
| `inputer_id` | VARCHAR | Dari session user |
| `branch_id` | INTEGER | FK ke enterprise.branch |

**Discriminators** (hardcoded di query, bukan filter user):
- `{kolom}` = `'{nilai}'` → {artinya}

## Menu Key

| Key | Label | Roles |
|---|---|---|
| `{domain}.{sub}.{action}` | `{Label}` | {ROLE1}, {ROLE2} |

## Keamanan

- **Menu key & aksi**: `{domain}.{sub}.{feature}` (`view`, `tambah`, `edit`, `hapus`, `detail`)
- **Scope cabang**: `resolve_branch` / `branch_scope` untuk endpoint list, by-id, laporan, export
- **Maker-checker**: pakai `save-and-submit` + extractor limit / hold guard (jika sensitif)
- **Identitas pelaku**: selalu dari session BFF (`session_json` → `require_actor`)
- **PII / Export**: kolom sensitif yang diperbolehkan keluar

## Catatan Implementasi

- {catatan penting yang tidak obvious dari specs di atas}
- {edge case yang perlu diperhatikan}
```

## Template plan.md

```markdown
# Plan: {Nama Fitur}
**Dibuat**: {tanggal}
**Target Portal**: {portal}

## Urutan Eksekusi

Layer 1 dan 2 bisa paralel jika tidak ada dependency.

---

## Layer 1 — DB/DWH (nuwis-db-migrator, haiku)

- [ ] `infra/db/migrations/V{NNN}__{slug}.sql` — {deskripsi singkat}
- [ ] `infra/db/migrations/dwh/v_{nama}.sql` — {hanya jika laporan}

**Apply setelah selesai**:
```bash
psql -U transaction -d mziss_{portal} -f infra/db/migrations/V{NNN}__{slug}.sql
```

---

## Layer 2 — Python API (nuwis-python-builder, haiku)

- [ ] `apps_{portal}/api-python/app/modules/{domain}/{group}/{entity}/__init__.py`
- [ ] `apps_{portal}/api-python/app/modules/{domain}/{group}/{entity}/router.py`
- [ ] `apps_{portal}/api-python/app/modules/{domain}/{group}/{entity}/service.py`
- [ ] `apps_{portal}/api-python/app/modules/{domain}/{group}/{entity}/schema.py`
- [ ] Daftarkan router di `apps_{portal}/api-python/app/main.py` (`prefix="/api"`)

---

## Layer 3 — BFF (nuwis-bff-builder, haiku)

- [ ] `apps_{portal}/bff-api/app/modules/{domain}/{group}.py`
- [ ] Daftarkan router di `apps_{portal}/bff-api/app/main.py`

---

## Layer 4 — Seed (nuwis-seed-gen, haiku)

- [ ] `infra/db/migrations/seed/{slug}-seed.sql`

**Apply setelah selesai** (baca DSN dari `infra/.env`):
```bash
bash -c 'set -a && source infra/.env && set +a && psql "${ISF_AUTH_DATABASE_URL_ZAKAT/host.containers.internal/localhost}" -f infra/db/migrations/seed/{slug}-seed.sql'
```

---

## Layer 5 — UI (nuwis-ui-builder, haiku)

- [ ] `apps_{portal}/web-vue/src/modules/{domain}/views/{group}/{Name}View.vue`
- [ ] Entry di `apps_{portal}/web-vue/src/modules/{domain}/routes.ts`
- [ ] Entry di `apps_{portal}/web-vue/src/shared/constants/menu-keys.ts`
- [ ] Entry di `apps_{portal}/web-vue/src/modules/{domain}/menu.ts` (jika menu baru)

---

## Layer 6 — Test & Security

- [ ] `testing/api-e2e/e2e-{slug}.sh`
- [ ] `apps_{portal}/api-python/tests/test_{module}.py` (jika logic kompleks)
- [ ] Security review (`/nuwis-security {slug}`) lulus tanpa HIGH

---

## Verifikasi

```bash
# Restart container setelah semua layer selesai
cd infra && podman-compose -f docker-compose.{portal}.yml restart api-python bff-api web-vue

# Jalankan E2E
bash testing/api-e2e/e2e-{slug}.sh
```

- [ ] E2E passed
- [ ] Login manual di browser, navigasi ke menu baru
- [ ] CRUD berhasil dari UI
```

## Template ADR (Architecture Decision Record)

```markdown
# ADR-{NNN}: {Judul Keputusan}
**Status**: Accepted
**Tanggal**: {tanggal}
**Portal**: {portal}

## Konteks

{Situasi atau masalah yang membutuhkan keputusan arsitektur}

## Keputusan

{Keputusan yang diambil, singkat dan jelas}

## Alasan

- {Alasan 1}
- {Alasan 2}

## Konsekuensi

**Positif**:
- {Konsekuensi positif}

**Negatif / Trade-off**:
- {Konsekuensi negatif yang diterima}
```

Simpan ADR kanonik di `docs/adr/{NNNN}-{slug}.md` (atau ADR khusus todo di `docs/todos/{YYYY-MM-DD}-{NNN}-{slug}/adr-{NNN}.md`).

---

## Ketentuan Keamanan (wajib — hasil audit `/nuwis-security --full` 2026-12-04)

Rujukan lengkap: `.agents/skills/nuwis-skill-security-review/SKILL.md` (checklist A1–F11). Ringkasan untuk peran ini:

- Template `specs.md` wajib memuat bagian **Keamanan**: menu key + aksi, scope cabang tiap endpoint (termasuk laporan/export), maker-checker & extractor limit, sumber identitas pelaku, data PII yang keluar, keputusan kebijakan (mis. self-approve) — tercatat sebagai ADR bila menyimpang dari default.
- `plan.md` memuat item "security review (`/nuwis-security <slug>`) lulus tanpa HIGH" sebelum fitur ditandai selesai.
- Dokumen tidak berisi password, DSN, token, atau data PII nyata (E1).
