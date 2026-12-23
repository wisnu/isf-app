#!/usr/bin/env python3
"""Generate data dictionary (Markdown per schema + DDL) dari DB live.

Pengganti `docs/build_isf_datadict.py` (hilang). Membaca katalog PostgreSQL langsung
lewat `psql` (tanpa driver Python), lalu menulis `<schema>.md`, `README.md`,
`ddl_all_schema.sql` (business DB) dan `ddl_isf_auth.sql` (auth DB).

DSN dibaca saat runtime dari `infra/.env` (tidak pernah dicetak):
  - business : DATABASE_URL_ZAKAT          (dev: mziss_laz_dev)
  - auth     : ISF_AUTH_DATABASE_URL_ZAKAT (dev: isf_auth_zakat_dev)

Pakai:
  python3 docs/reference/datadictionary/build_datadict.py            # semua
  python3 docs/reference/datadictionary/build_datadict.py --no-ddl   # tanpa pg_dump
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ENV_FILE = REPO / "infra" / ".env"
PG_DUMP = "/usr/lib/postgresql/16/bin/pg_dump"  # samakan dengan versi server (16)

# Metadata per schema: Domain, Table Type default, Classification, Source of Truth.
SCHEMA_META: dict[str, dict] = {
    "accounting": dict(domain="Accounting", ttype="transaction", cls="restricted", sot=True),
    "dashboard": dict(domain="Entity", ttype="configuration", cls="internal", sot=True),
    "dwh": dict(domain="Reporting", ttype="reporting", cls="internal", sot=False,
                intro=(
                    "Schema datamart (dibangun ETL + view laporan untuk `report-api`/dashboard). "
                    "Bukan source of truth: data turunan dari `transaction`, `fund`, `program`, `personalia`.\n\n"
                    "- **dim_** = dimensi (branch, donor, fund_type)\n"
                    "- **dm_** / **agg_** = agregat (umumnya grain `(year, month, branch_key, fund_entity, …)`)\n"
                    "- **fact_** = fakta (grain bulanan)\n"
                    "- **etl_** = meta pipeline (run log + watermark)\n"
                    "- **v_*** = view laporan, sumber file `infra/db/migrations/dwh/v_*.sql`\n"
                )),
    "enterprise": dict(domain="Entity", ttype="master", cls="internal", sot=True),
    "fund": dict(domain="Funding", ttype="transaction", cls="confidential", sot=True),
    "migration": dict(domain="Temporary", ttype="temporary", cls="internal", sot=False),
    "otorisasi": dict(domain="Authorization", ttype="transaction", cls="confidential", sot=True,
                      intro=(
                          "Schema baru maker-checker. Lifecycle status, sweeper, dan recovery: "
                          "`docs/reference/architecture/authorization.md` dan "
                          "`infra/db/migrations/otorisasi/README.md`.\n"
                      )),
    "personalia": dict(domain="Entity", ttype="master", cls="confidential", sot=True),
    "program": dict(domain="Needs Review", ttype="unknown", cls="internal", sot=True),
    "public": dict(domain="Unknown", ttype="unknown", cls="internal", sot=True),
    "school": dict(domain="Needs Review", ttype="master", cls="internal", sot=True),
    "transaction": dict(domain="Needs Review", ttype="transaction", cls="confidential", sot=True),
    "isf_auth": dict(domain="Identity", ttype="master", cls="restricted", sot=True,
                     intro=(
                         "Schema auth DB (`isf_auth_zakat` / `isf_auth_wakaf`), hanya diakses `bff-api`. "
                         "Struktur wakaf sama kecuali tabel yang belum dimigrasikan (lihat `../schema.md`).\n"
                     )),
}

# Tabel sisa/backup → temporary + bukan source of truth.
TEMP_RE = re.compile(r"^(tmp|temp|zz_)|_bak_|_(bck|bak|backup|old|ori)(\d+)?$|bck\d{6,}|^cutoff_|_\d{8}$")

# Heuristik PII dari nama kolom (wajib diverifikasi manual).
PII_FULL_RE = re.compile(r"password|passwd|secret(?!ary)|token|^enc_|hash|credential|public_key|user_handle|p256dh|^auth$")
PII_PARTIAL_RE = re.compile(
    r"address|alamat|phone|telp|telepon|mobile|(^|_)hp(_|$)|email|birth|lahir|identit|ktp|(^|_)nik$|npwp|npwz"
    r"|ibu_kandung|mothername|fathername|accountno|account_no|rekening|norek"
    r"|donorname|customername|mustahiqname|individuname|employeename|marketername|debtorname"
    r"|full_name|first_name|last_name|nama_lengkap|cpname|contactperson|^ip$|ip_address|user_agent|^ua$|^username$"
)

CATALOG_SQL = r"""
with s as (select oid, nspname from pg_namespace where nspname = :'schema'),
cols as (
  select c.oid relid, json_agg(json_build_object(
      'name', a.attname, 'type', format_type(a.atttypid, a.atttypmod),
      'notnull', a.attnotnull, 'default', pg_get_expr(d.adbin, d.adrelid),
      'comment', col_description(c.oid, a.attnum)) order by a.attnum) cols
  from pg_class c join s on s.oid = c.relnamespace
  join pg_attribute a on a.attrelid = c.oid and a.attnum > 0 and not a.attisdropped
  left join pg_attrdef d on d.adrelid = c.oid and d.adnum = a.attnum
  where c.relkind in ('r','p','v','m','c') group by c.oid),
cons as (
  select co.conrelid relid, json_agg(json_build_object(
      'name', co.conname, 'type', co.contype, 'def', pg_get_constraintdef(co.oid),
      'cols', (select json_agg(a.attname order by k.ord) from unnest(co.conkey) with ordinality k(n, ord)
               join pg_attribute a on a.attrelid = co.conrelid and a.attnum = k.n))
      order by co.contype, co.conname) cons
  from pg_constraint co join pg_class c on c.oid = co.conrelid join s on s.oid = c.relnamespace
  group by co.conrelid),
idx as (
  select i.indrelid relid, json_agg(json_build_object(
      'name', ic.relname, 'unique', i.indisunique, 'method', am.amname,
      'cols', (select json_agg(pg_get_indexdef(i.indexrelid, k.ord::int, true) order by k.ord)
               from generate_series(1, i.indnkeyatts) k(ord)),
      'pred', pg_get_expr(i.indpred, i.indrelid)) order by ic.relname) idx
  from pg_index i join pg_class ic on ic.oid = i.indexrelid join pg_am am on am.oid = ic.relam
  join pg_class c on c.oid = i.indrelid join s on s.oid = c.relnamespace
  where not exists (select 1 from pg_constraint co where co.conindid = i.indexrelid)
  group by i.indrelid),
rels as (
  select json_agg(json_build_object(
      'name', c.relname, 'kind', c.relkind, 'comment', obj_description(c.oid, 'pg_class'),
      'est_rows', c.reltuples::bigint,
      'cols', coalesce(cols.cols, '[]'), 'cons', coalesce(cons.cons, '[]'), 'idx', coalesce(idx.idx, '[]'))
      order by c.relname) j
  from pg_class c join s on s.oid = c.relnamespace
  left join cols on cols.relid = c.oid left join cons on cons.relid = c.oid left join idx on idx.relid = c.oid
  where c.relkind in ('r','p','v','m','c')
    and not (c.relkind = 'c' and exists (select 1 from pg_type t where t.typrelid = c.oid and t.typtype <> 'c'))),
seqs as (
  select json_agg(json_build_object(
      'name', sq.sequencename, 'start', sq.start_value, 'last', sq.last_value, 'inc', sq.increment_by,
      'cache', sq.cache_size, 'cycle', sq.cycle,
      'owned', (select dc.relname || '.' || da.attname from pg_depend dp
                join pg_class dc on dc.oid = dp.refobjid
                join pg_attribute da on da.attrelid = dp.refobjid and da.attnum = dp.refobjsubid
                where dp.objid = (quote_ident(sq.schemaname) || '.' || quote_ident(sq.sequencename))::regclass
                  and dp.deptype in ('a','i') and dp.classid = 'pg_class'::regclass limit 1))
      order by sq.sequencename) j
  from pg_sequences sq where sq.schemaname = :'schema')
select json_build_object('rels', coalesce((select j from rels), '[]'),
                         'seqs', coalesce((select j from seqs), '[]'));
"""

SCHEMAS_SQL = """select coalesce(json_agg(nspname order by nspname), '[]') from pg_namespace
where nspname not like 'pg\\_%' and nspname <> 'information_schema';"""


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def dsn_for(env: dict[str, str], var: str) -> str:
    return env[var].replace("host.containers.internal", "localhost")


def psql_json(dsn: str, sql: str, **vars_: str):
    cmd = ["psql", dsn, "-X", "-At", "-v", "ON_ERROR_STOP=1"]
    for k, v in vars_.items():
        cmd += ["-v", f"{k}={v}"]
    out = subprocess.run(cmd, input=sql, capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit(f"psql gagal: {out.stderr.strip()}")
    return json.loads(out.stdout)


def anchor(schema: str, table: str) -> str:
    return "table-" + re.sub(r"[^a-z0-9]+", "-", f"{schema}-{table}".lower()).strip("-")


def esc(v) -> str:
    if v is None:
        return ""
    return str(v).replace("|", "\\|").replace("\n", " ")


def code(v) -> str:
    return f"`{esc(v)}`" if v not in (None, "") else ""


def pii(col: str) -> tuple[str, str, str]:
    n = col.lower()
    if PII_FULL_RE.search(n):
        return "YES", "full", "synthetic_only"
    if PII_PARTIAL_RE.search(n):
        return "YES", "partial", "synthetic_only"
    return "NO", "none", "reference_allowed"


def table_meta(schema: str, table: str) -> tuple[str, bool]:
    m = SCHEMA_META.get(schema, dict(ttype="unknown", sot=True))
    if schema not in ("migration",) and TEMP_RE.search(table):
        return "temporary", False
    return m["ttype"], m["sot"]


def render_schema(schema: str, cat: dict, source: str) -> tuple[str, dict]:
    meta = SCHEMA_META.get(schema, dict(domain="Unknown", ttype="unknown", cls="internal", sot=True))
    rels = cat["rels"]
    tables = [r for r in rels if r["kind"] in ("r", "p")]
    views = [r for r in rels if r["kind"] in ("v", "m")]
    ctypes = [r for r in rels if r["kind"] == "c"]
    seqs = cat["seqs"]

    # Sequence → kolom pemakai (dari default nextval).
    used_by: dict[str, list[str]] = {}
    for t in tables:
        for c in t["cols"]:
            m = re.search(r"nextval\('([^']+)'", c["default"] or "")
            if m:
                seq = m.group(1).split(".")[-1].strip('"')
                used_by.setdefault(seq, []).append(f"{t['name']}.{c['name']}")

    L: list[str] = [f"# Data Dictionary — Schema `{schema}`", ""]
    L.append(f"Di-generate oleh `build_datadict.py` dari DB `{source}` pada {dt.date.today().isoformat()}. "
             "Field heuristik (`Domain`, `Table Type`, `PII`, `Masking`, `Seed`) wajib diverifikasi manual; "
             "`Description` / `Catatan` diambil dari `COMMENT ON` bila ada, selain itu `needs_review`. "
             "Perubahan manual di file ini akan tertimpa saat regenerasi: simpan deskripsi sebagai `COMMENT ON` di DB.")
    L.append("")
    if meta.get("intro"):
        L += [meta["intro"].rstrip(), ""]

    if seqs:
        L += [f"## Sequences: `{schema}`", "",
              "| Nama | Schema | Owned By | Used By | Start | Last Value | Increment | Cache | Cycle | Catatan |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for s in seqs:
            ub = ", ".join(f"`{u}`" for u in used_by.get(s["name"], [])) or "needs_review"
            note = "" if (s["owned"] or s["name"] in used_by) else "Dipakai via kode (nextval eksplisit) / perlu mapping"
            L.append(f"| `{s['name']}` | `{schema}` | {code(s['owned'])} | {ub} | {esc(s['start'])} | "
                     f"{esc(s['last'])} | {esc(s['inc'])} | {esc(s['cache'])} | {'YES' if s['cycle'] else 'NO'} | {note} |")
        L.append("")

    if ctypes:
        L += ["## Composite Types", ""]
        for t in ctypes:
            L += [f"### `{schema}.{t['name']}`", "", "```sql"]
            L += [",\n".join(f"{c['name']} {c['type']}" for c in t["cols"])]
            L += ["```", ""]

    if views:
        L += ["## Views", "", "| Nama | Schema | Jenis | Kolom | Catatan |", "| --- | --- | --- | ---: | --- |"]
        for v in views:
            kind = "materialized" if v["kind"] == "m" else "view"
            L.append(f"| `{v['name']}` | `{schema}` | {kind} | {len(v['cols'])} | "
                     f"{esc(v['comment']) or 'needs_review (definisi lihat DDL)'} |")
        L.append("")

    L += ["## Tables", "", "Daftar table:", ""]
    for t in tables:
        L.append(f"- [`{schema}.{t['name']}`](#{anchor(schema, t['name'])}) — {len(t['cols'])} kolom")
    L.append("")

    pii_count = 0
    for t in tables:
        ttype, sot = table_meta(schema, t["name"])
        keys: dict[str, set[str]] = {}
        for co in t["cons"]:
            tag = {"p": "PK", "u": "UK", "f": "FK"}.get(co["type"])
            if tag:
                for c in co["cols"] or []:
                    keys.setdefault(c, set()).add(tag)
        L += [f"### Table `{schema}.{t['name']}` <a id=\"{anchor(schema, t['name'])}\"></a>", "",
              "| Field | Value |", "| --- | --- |",
              f"| Schema | `{schema}` |", f"| Table | `{t['name']}` |",
              f"| Domain | `{meta['domain']}` |", f"| Table Type | `{ttype}` |",
              f"| Classification | `{meta['cls']}` |", f"| Source of Truth | {'YES' if sot else 'NO'} |",
              f"| Estimasi Baris | {max(t['est_rows'], 0):,} |".replace(",", "."),
              f"| Description | {esc(t['comment']) or 'needs_review'} |", "",
              "| # | Kolom | Tipe | Nullable | Default | Key | PII | Masking | Seed | Source of Truth | Catatan |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for i, c in enumerate(t["cols"], 1):
            p, mask, seed = pii(c["name"])
            pii_count += p == "YES"
            key = ", ".join(k for k in ("PK", "UK", "FK") if k in keys.get(c["name"], ()))
            L.append(f"| {i} | `{c['name']}` | `{esc(c['type'])}` | {'NO' if c['notnull'] else 'YES'} | "
                     f"{code(c['default'])} | {key} | {p} | {mask} | {seed} | {'YES' if sot else 'NO'} | "
                     f"{esc(c['comment']) or 'needs_review'} |")
        L.append("")
        if t["cons"]:
            L += ["#### Constraints", "", "| Nama | Tipe | Definisi |", "| --- | --- | --- |"]
            names = {"p": "PRIMARY KEY", "u": "UNIQUE", "f": "FOREIGN KEY", "c": "CHECK", "x": "EXCLUDE", "n": "NOT NULL"}
            for co in t["cons"]:
                L.append(f"| `{co['name']}` | {names.get(co['type'], co['type'])} | `{esc(co['def'])}` |")
            L.append("")
        if t["idx"]:
            L += ["#### Indexes", "", "| Nama | Kolom | Unique | Method | Predicate |", "| --- | --- | --- | --- | --- |"]
            for ix in t["idx"]:
                cols = ", ".join(f"`{esc(c)}`" for c in ix["cols"] or [])
                L.append(f"| `{ix['name']}` | {cols} | {'YES' if ix['unique'] else 'NO'} | {ix['method']} | {code(ix['pred'])} |")
            L.append("")

    stats = dict(tables=len(tables), seqs=len(seqs), views=len(views), types=len(ctypes), pii=pii_count)
    return "\n".join(L).rstrip() + "\n", stats


def pg_dump(dsn: str, out: Path, schemas: list[str]) -> None:
    cmd = [PG_DUMP, "--schema-only", "--no-owner", "--no-privileges"]
    for s in schemas:
        cmd += ["-n", s]
    with out.open("w") as f:
        r = subprocess.run(cmd + [dsn], stdout=f, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        sys.exit(f"pg_dump gagal: {r.stderr.strip()}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-ddl", action="store_true", help="lewati pg_dump DDL")
    args = ap.parse_args()

    env = load_env()
    targets = [("DATABASE_URL_ZAKAT", "ddl_all_schema.sql"), ("ISF_AUTH_DATABASE_URL_ZAKAT", "ddl_isf_auth.sql")]
    index: list[tuple[str, str, dict]] = []
    for var, ddl_name in targets:
        dsn = dsn_for(env, var)
        dbname = psql_json(dsn, "select to_json(current_database());")
        schemas = psql_json(dsn, SCHEMAS_SQL)
        for schema in schemas:
            cat = psql_json(dsn, CATALOG_SQL, schema=schema)
            if not cat["rels"] and not cat["seqs"]:
                continue  # schema kosong (mis. public di auth DB) — jangan timpa file schema lain
            md, stats = render_schema(schema, cat, dbname)
            (HERE / f"{schema}.md").write_text(md)
            index.append((schema, dbname, stats))
            print(f"{dbname}.{schema}: {stats}")
        if not args.no_ddl:
            pg_dump(dsn, HERE / ddl_name, schemas)

    R = ["# Data Dictionary — Index", "",
         f"Di-generate oleh [`build_datadict.py`](build_datadict.py) dari DB dev pada {dt.date.today().isoformat()}. "
         "Peta tingkat tinggi (domain, relasi, kode diskriminator): [`../schema.md`](../schema.md).", "",
         "| Schema | DB sumber | File | Tables | Sequences | Views | Types | Kolom PII (heuristik) |",
         "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    tot = dict(tables=0, seqs=0, views=0, types=0, pii=0)
    for schema, db, st in index:
        R.append(f"| `{schema}` | `{db}` | [{schema}.md]({schema}.md) | {st['tables']} | {st['seqs']} | "
                 f"{st['views']} | {st['types']} | {st['pii']} |")
        for k in tot:
            tot[k] += st[k]
    R.append(f"| **Total** | | | **{tot['tables']}** | **{tot['seqs']}** | **{tot['views']}** | "
             f"**{tot['types']}** | **{tot['pii']}** |")
    R += ["", "## DDL", "",
          "- [`ddl_all_schema.sql`](ddl_all_schema.sql) — `pg_dump --schema-only` business DB (semua schema).",
          "- [`ddl_isf_auth.sql`](ddl_isf_auth.sql) — `pg_dump --schema-only` auth DB.", "",
          "## Regenerasi", "", "```bash",
          "python3 docs/reference/datadictionary/build_datadict.py          # md + DDL",
          "python3 docs/reference/datadictionary/build_datadict.py --no-ddl # md saja",
          "```", "",
          "DSN dibaca runtime dari `infra/.env` (`DATABASE_URL_ZAKAT`, `ISF_AUTH_DATABASE_URL_ZAKAT`), tidak dicetak. "
          "Sumbernya portal **Zakat** dev; struktur Wakaf hampir sama, perbedaannya di `../schema.md` §11.", "",
          "## Catatan", "",
          "- `Description` dan `Catatan` kolom berasal dari `COMMENT ON TABLE/COLUMN`. Isi deskripsi di DB "
          "(lewat migrasi), bukan edit file ini: regenerasi menimpa semua file.",
          "- Heuristik **PII / Masking / Seed** berbasis nama kolom (regex `PII_*_RE` di skrip), wajib diverifikasi "
          "sebelum dipakai untuk masking policy atau strategi seeder.",
          "- `Domain`, `Table Type`, `Classification`, `Source of Truth` default per schema (`SCHEMA_META`). Tabel "
          "bernama `tmp_*`, `temp*`, `*_bck`, `*_old`, `cutoff_*` ditandai `temporary` dan bukan source of truth.",
          "- Business DB hampir tanpa foreign key; kolom `Key` menampilkan PK/UK/FK yang benar-benar ada di DB. "
          "Relasi logis ada di `../schema.md` §5.",
          "- `Estimasi Baris` = `pg_class.reltuples` (statistik ANALYZE), bukan `count(*)`."]
    (HERE / "README.md").write_text("\n".join(R) + "\n")


if __name__ == "__main__":
    main()
