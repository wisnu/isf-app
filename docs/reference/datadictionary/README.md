# Data Dictionary — Index

Di-generate oleh [`build_datadict.py`](build_datadict.py) dari DB dev pada 2026-12-23. Peta tingkat tinggi (domain, relasi, kode diskriminator): [`../schema.md`](../schema.md).

| Schema | DB sumber | File | Tables | Sequences | Views | Types | Kolom PII (heuristik) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| `accounting` | `mziss_laz_dev` | [accounting.md](accounting.md) | 65 | 10 | 6 | 0 | 7 |
| `dashboard` | `mziss_laz_dev` | [dashboard.md](dashboard.md) | 9 | 9 | 4 | 0 | 5 |
| `dwh` | `mziss_laz_dev` | [dwh.md](dwh.md) | 16 | 12 | 51 | 0 | 6 |
| `enterprise` | `mziss_laz_dev` | [enterprise.md](enterprise.md) | 76 | 23 | 1 | 0 | 35 |
| `fund` | `mziss_laz_dev` | [fund.md](fund.md) | 39 | 69 | 0 | 0 | 48 |
| `migration` | `mziss_laz_dev` | [migration.md](migration.md) | 92 | 2 | 0 | 0 | 131 |
| `otorisasi` | `mziss_laz_dev` | [otorisasi.md](otorisasi.md) | 4 | 2 | 0 | 0 | 0 |
| `personalia` | `mziss_laz_dev` | [personalia.md](personalia.md) | 93 | 40 | 0 | 0 | 23 |
| `program` | `mziss_laz_dev` | [program.md](program.md) | 180 | 65 | 7 | 0 | 127 |
| `public` | `mziss_laz_dev` | [public.md](public.md) | 15 | 5 | 1 | 1 | 4 |
| `school` | `mziss_laz_dev` | [school.md](school.md) | 102 | 1 | 0 | 0 | 55 |
| `transaction` | `mziss_laz_dev` | [transaction.md](transaction.md) | 226 | 86 | 18 | 0 | 117 |
| `isf_auth` | `isf_auth_zakat_dev` | [isf_auth.md](isf_auth.md) | 16 | 6 | 0 | 0 | 16 |
| **Total** | | | **933** | **330** | **88** | **1** | **574** |

## DDL

- [`ddl_all_schema.sql`](ddl_all_schema.sql) — `pg_dump --schema-only` business DB (semua schema).
- [`ddl_isf_auth.sql`](ddl_isf_auth.sql) — `pg_dump --schema-only` auth DB.

## Regenerasi

```bash
python3 docs/reference/datadictionary/build_datadict.py          # md + DDL
python3 docs/reference/datadictionary/build_datadict.py --no-ddl # md saja
```

DSN dibaca runtime dari `infra/.env` (`DATABASE_URL_ZAKAT`, `ISF_AUTH_DATABASE_URL_ZAKAT`), tidak dicetak. Sumbernya portal **Zakat** dev; struktur Wakaf hampir sama, perbedaannya di `../schema.md` §11.

## Catatan

- `Description` dan `Catatan` kolom berasal dari `COMMENT ON TABLE/COLUMN`. Isi deskripsi di DB (lewat migrasi), bukan edit file ini: regenerasi menimpa semua file.
- Heuristik **PII / Masking / Seed** berbasis nama kolom (regex `PII_*_RE` di skrip), wajib diverifikasi sebelum dipakai untuk masking policy atau strategi seeder.
- `Domain`, `Table Type`, `Classification`, `Source of Truth` default per schema (`SCHEMA_META`). Tabel bernama `tmp_*`, `temp*`, `*_bck`, `*_old`, `cutoff_*` ditandai `temporary` dan bukan source of truth.
- Business DB hampir tanpa foreign key; kolom `Key` menampilkan PK/UK/FK yang benar-benar ada di DB. Relasi logis ada di `../schema.md` §5.
- `Estimasi Baris` = `pg_class.reltuples` (statistik ANALYZE), bukan `count(*)`.
