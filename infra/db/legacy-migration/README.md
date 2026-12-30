# Legacy DB → isf-app migration

Membawa DB produksi aplikasi legacy (DAF, PostgreSQL 12) ke struktur yang dibutuhkan isf-app.
Analisis, diff, dan checklist go-live:
[zakat](../../../docs/todos/2026-11-18-001-legacy-db-migration-zakat/README.md) ·
[wakaf](../../../docs/todos/2026-11-18-002-legacy-db-migration-wakaf/README.md).

```
legacy-migration/
├── tools/
│   ├── compare_schema.py      diff katalog 2 DB (schema/tabel/kolom/constraint/index/view/function/trigger)
│   ├── data_diff.py           diff isi tabel kecil per primary key (cari config isf-app vs data prod)
│   ├── gen_new_schema_ddl.sh  regenerate 02/03 + auth/11/12 dari DB referensi isf-app (PG12-compatible)
│   ├── provision_auth_users.py  enterprise.userapp → isf_auth.users/credentials/tenant_memberships
│   ├── run_auth_migration.sh  runner auth generik (dipanggil wrapper <portal>/run_auth_migration.sh)
│   ├── lib_migration.sh       inti kedua runner: satu transaksi + bukti dry-run (sidik jari sebelum/sesudah)
│   ├── render_sql.py          gabungkan langkah + \ir; buang BEGIN/COMMIT/CONCURRENTLY milik file (salinan sementara)
│   ├── check_registry.py      tolak jalan bila ada migration yang belum terdaftar / berubah
│   └── sql/                   penjaga sequence, sidik jari, preflight auth upgrade
├── zakat/
│   ├── 00_preflight.sql       guard read-only (DB benar? sudah pernah dimigrasi?)
│   ├── 01_legacy_tables.sql   kolom/default/index tambahan di tabel legacy + backfill data
│   ├── 02_schema_otorisasi.sql  GENERATED
│   ├── 03_schema_dwh.sql        GENERATED (14 tabel + 29 view laporan)
│   ├── 04_reference_data.sql  entity_config, dim_fund_type, dim_branch
│   ├── 05_postcheck.sql       assert hasil (gagal → seluruh migrasi rollback)
│   ├── 00_preflight_upgrade.sql  guard mode --upgrade
│   ├── 06_incremental.sql     \ir semua migration setelah snapshot 01–04 (otorisasi, keuangan, HR, aset, ATK, dwh, entity)
│   ├── 06a_/06b_backup_*.sql  hitung + cadangkan baris yang akan dihapus personalia/002 & 007
│   ├── 07_postcheck_incremental.sql  assert setiap objek hasil 06
│   ├── migrations_excluded.tsv  migration yang sengaja tidak dipanggil: path, hash, alasan
│   ├── 90_grants_optional.sql GRANT ke role aplikasi (jalankan terpisah bila perlu)
│   ├── 99_rollback.sql        batalkan migrasi
│   ├── run_migration.sh       runner business DB: 00–07 dalam SATU transaksi; --upgrade | --dry-run
│   ├── run_auth_migration.sh  wrapper auth DB: init | upgrade | sync-users
│   └── auth/
│       ├── 10_preflight.sql         guard (auth DB kosong & bukan business DB)
│       ├── 11_schema_isf_auth.sql   GENERATED
│       ├── 12_reference_data.sql    GENERATED — tenants, menu (105), role_menu_permission (377)
│       ├── 13_postcheck.sql         assert (user aktif punya password + tenant, akun demo tidak aktif, tabel, kolom & menu 14 ada)
│       ├── 14_isf_auth_incremental.sql  \ir migrasi infra/db/migrations/isf_auth/* setelah snapshot 11
│       │                                (push_subscription, user_session+passkey, export_job,
│       │                                announcement + menu appadmin.announcement,
│       │                                kolom user_credentials.password_changed_at,
│       │                                login_failure + users.session_version)
│       ├── 15_menu_incremental.sql      menu_cache_version + \ir seed menu/izin setelah snapshot 12 (→ 201 menu bersama 14)
│       ├── 14a/15a/15b                  jaga keputusan admin saat diulang + backfill izin tulis (sekali)
│       ├── 16_postcheck_incremental.sql assert semua menu_key yang dipakai kode ada, aktif, dan punya izin view;
│       │                                setiap aksi tulis yang dituntut bff-api dimiliki minimal satu peran
│       └── 99_rollback.sql
└── wakaf/                     struktur sama, lebih kecil: tanpa otorisasi (02) & data referensi (04)
    ├── 00_preflight.sql  01_legacy_tables.sql (3 kolom budgetowner)  03_schema_dwh.sql (13 tabel + 4 view)
    ├── 05_postcheck.sql  90_grants_optional.sql  99_rollback.sql  run_migration.sh  run_auth_migration.sh
    └── auth/  10–14, 99   (12: menu 18, role_menu_permission 109; 14: push + session/passkey + login_failure
                                 + password_changed_at)
```

Kedua portal saling menjaga: skrip zakat menolak DB wakaf dan sebaliknya (pembeda COA:
akun 410103 di wakaf = "PENERIMAAN OPERASIONAL WAKAF …"), termasuk runner auth.

## Menjalankan

Contoh di bawah untuk zakat; untuk wakaf ganti `zakat/` → `wakaf/` dan nama DB
(`mziss_wakaf_origin`, auth DB `isf_auth_wakaf_*`).

```bash
# 1. Restore backup produksi (sebagai role aplikasi, tanpa owner/ACL asli)
createdb -h localhost -U transaction -T template0 mziss_laz_origin
pg_restore -h localhost -U transaction -d mziss_laz_origin --no-owner --no-acl -j 4 \
  db/mziss_laz_YYYY-MM-DD_HH.MM.backup
#   error "schema public already exists" = wajar, abaikan

# 2. Dry-run (semua langkah lalu ROLLBACK)
PGPASSWORD=... infra/db/legacy-migration/zakat/run_migration.sh mziss_laz_origin --dry-run

# 3. Migrasi
PGPASSWORD=... infra/db/legacy-migration/zakat/run_migration.sh mziss_laz_origin

# 4. (Opsional) bila objek masih dimiliki role legacy per-schema
psql -d mziss_laz_origin -v app_role=transaction -f infra/db/legacy-migration/zakat/90_grants_optional.sql
```

```bash
# 5. Auth DB (isf_auth_zakat) — buat DB kosong, init schema + menu/RBAC, provisikan user produksi
createdb -h localhost -U transaction -T template0 isf_auth_zakat_prod
PGPASSWORD=... infra/db/legacy-migration/zakat/run_auth_migration.sh init mziss_laz_origin isf_auth_zakat_prod --dry-run
PGPASSWORD=... infra/db/legacy-migration/zakat/run_auth_migration.sh init mziss_laz_origin isf_auth_zakat_prod \
  --out /secure/path/initial-passwords.csv
#   → CSV (0600) berisi password sementara 32 user aktif: bagikan lewat jalur aman lalu HAPUS.

# 6. Menjelang cut-over (user baru di legacy): sinkron ulang, password lama tidak diubah
PGPASSWORD=... infra/db/legacy-migration/zakat/run_auth_migration.sh sync-users mziss_laz_origin isf_auth_zakat_prod \
  --out /secure/path/new-user-passwords.csv
#   CSV hanya dibuat bila ada user baru; file yang sudah ada dengan nama sama akan tertimpa.
#   opsi tambahan via env: EXTRA_PROVISION_ARGS="--deactivate-orphans" | "--reset-passwords"
```

⚠️ **Jangan start bff-api ke auth DB sebelum langkah 5 selesai** — bila `isf_auth.users`
kosong, BFF otomatis men-seed akun demo `ADMIN/admin123` (`app/services/auth_seed.py`).

Provisioning butuh `asyncpg` + `bcrypt`; bila tidak ada di python host, runner otomatis
memakai image `localhost/isf-zakat-bff-api:dev` (override: `BFF_IMAGE`) — hash identik dengan
yang diverifikasi BFF.

Env: `PGHOST` (localhost), `PGPORT` (5432), `PGUSER` (transaction), `PGPASSWORD`.
Durasi pada backup 2026-12-15 (2,4 GB) di container uji (fsync off): jalan penuh 15–21 detik, `--upgrade` 4–9 detik.

## DB yang sudah dimigrasi tools versi lama (zakat)

Hanya menambahkan 06/07 dan 14–16; aman diulang. Hentikan api-python, bff-api, dan report-api dulu: tabel
terkunci selama transaksi, dan `nextval` sesi lain menunggu. Submission `PROCESSING` membuat preflight menolak.

```bash
Z=infra/db/legacy-migration/zakat
$Z/run_migration.sh <business_db> --upgrade --dry-run && $Z/run_migration.sh <business_db> --upgrade
$Z/run_auth_migration.sh upgrade <business_db> <auth_db> --dry-run && $Z/run_auth_migration.sh upgrade <business_db> <auth_db>
```

`upgrade` auth tidak menyentuh user & password. User perlu logout + login agar menu baru terlihat.

## Izin peran (zakat)

BFF memeriksa aksi menurut method (POST→`tambah`, PUT/PATCH→`edit`, DELETE→`hapus`), sedangkan snapshot 12 hampir
seluruhnya `view`. `auth/15a` melengkapi izin tulisnya, sekali per DB, sampai sama dengan DB dev (2.641 izin).

- Diulang: izin pada menu lama yang dicabut atau diberi admin dipertahankan (`auth/15b`); jumlah yang bertambah per
  peran tercetak sebagai `NOTICE: IZIN …`. Batasnya: izin yang dicabut admin SEBELUM backfill pertama tidak dikenali.
- Seed yang memberi izin baru untuk menu LAMA harus di-`\ir` setelah `15b`, kalau tidak akan dibatalkan di DB lama.
- `finance.transactions.fund_transfer:tambah` tidak dimiliki peran mana pun (sama dengan dev), jadi POST Transfer Antar
  Rekening ditolak 403 sampai admin memberi izinnya.

## Perilaku transaksi

- Semua langkah satu transaksi. File di `infra/db/migrations/` tidak diubah: `BEGIN`/`COMMIT` di dalamnya dibuang
  hanya dari salinan sementara yang dijalankan. Perintah yang tidak bisa dijamin rollback (`VACUUM`, `\!`, …) ditolak.
- `CREATE INDEX CONCURRENTLY` dijalankan sebagai `CREATE INDEX` biasa. Gagal di tengah → rollback penuh, tanpa index
  INVALID; imbalannya tabel tidak bisa ditulis sampai transaksi selesai.
- `setval` ikut rollback (`tools/sql/guard_sequences.sql`). Dry-run membandingkan struktur dan nilai sequence
  sebelum/sesudah, dan gagal bila berbeda. Karena itu jangan jalankan saat ada sesi lain yang menulis.

## Data yang dihapus (zakat)

Jumlah per tabel tercetak sebagai `NOTICE: HAPUS …`. Pada backup 2026-12-15:

| Migration | Tabel personalia | Dihapus | Cadangan (schema personalia) |
|---|---|---|---|
| 002 | inventorystock (cabang NULL, qty 0, tidak dirujuk) | 78 dari 148 | zz_bak_legacymig_inventorystock |
| 007 | performanceitem (tanpa performanceappraisal) | 238 dari 238 | zz_bak_20261206_performanceitem |
| 007 | performanceworkunitparameter (tanpa workunit) | 384 dari 464 | zz_bak_20261206_performanceworkunitparameter |
| 007 | targetachievement (duplikat karyawan+tahun) | 3 dari 8 | zz_bak_20261206_targetachievement |

`99_rollback.sql` mengembalikan baris itu dari cadangan; batasannya tertulis di file tersebut.

## Memverifikasi / mengulang diff

```bash
cd infra/db/legacy-migration
# struktur
python3 tools/compare_schema.py --source mziss_laz_origin --target mziss_laz --out-dir /tmp/cmp
# isi tabel config/master
python3 tools/data_diff.py --source mziss_laz_origin --target mziss_laz \
  --diff-json /tmp/cmp/diff.json --out /tmp/cmp/data-diff.json
# setelah migrasi, harusnya: semua only_target/only_source = 0
```

Server berbeda: `--source-port` / `--target-port`.

## Bila struktur isf-app berubah

1. Tambahkan migrasi bernomor seperti biasa di `infra/db/migrations/`.
2. Perubahan di schema `otorisasi`/`dwh`/`isf_auth` → `tools/gen_new_schema_ddl.sh`
   (zakat: tanpa argumen; wakaf: `tools/gen_new_schema_ddl.sh mziss_wakaf wakaf isf_auth_wakaf`).
3. Zakat: panggil file-nya dengan `\ir` di `06_incremental.sql` (bisnis) atau `auth/14`/`auth/15`, dan tambahkan
   objek/menu-nya di `07_postcheck_incremental.sql` atau `auth/16_postcheck_incremental.sql`. Bila memang tidak perlu,
   catat di `migrations_excluded.tsv` dengan alasannya. Runner menolak jalan sampai salah satunya dilakukan.
4. Wakaf (belum punya 06 dan registry): perubahan tabel legacy → `01_legacy_tables.sql` (aditif, `IF NOT EXISTS`),
   lalu perbarui `05_postcheck.sql`.
5. Ulangi dry-run + `compare_schema.py`.
