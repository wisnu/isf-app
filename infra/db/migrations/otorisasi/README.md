# Migrasi schema `otorisasi`

File di folder ini idempoten (`IF NOT EXISTS`) dan dijalankan berurutan per portal.

| Portal | DB | Urutan apply |
|---|---|---|
| Zakat | `mziss_laz` | 001, 002, 003, 004, 005, 006, 007, 008 |
| Wakaf | `mziss_wakaf` | 001, 002, 003, 004, 005, 006, **lewati 007**, 008 |

`007_submission_budget_hold_index.sql` khusus anggaran (`budget_update`/`budget_delete`)
zakat — tidak relevan di wakaf. `008` untuk `budget_owner` (aman di kedua DB).

Seed terkait (`../seed/`): `seed-otorisasi-entity-config-wakaf.sql` → `mziss_wakaf` saja;
`seed-menu-otorisasi-wakaf.sql` → `isf_auth_wakaf` (lalu user logout + login).

## Contoh apply

DSN dibaca dari `infra/.env` saat runtime (tanpa `echo`, tanpa kredensial di file):

```bash
set -a; . infra/.env; set +a
for n in 001 002 003 004 005 006 008; do
  psql "$DATABASE_URL_WAKAF" -v ON_ERROR_STOP=1 -f infra/db/migrations/otorisasi/${n}_*.sql
done
# zakat: gunakan $DATABASE_URL_ZAKAT dan sertakan 007
```
