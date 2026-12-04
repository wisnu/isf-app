# ADR-0001: Otorisasi (maker-checker) portal wakaf — port generik core + registry per portal

**Status**: Diterima (user, 2026-12-04 — Q2 sub-key, Q4 cabang sendiri, Q5 rename)
**Tanggal**: 2026-12-04
**Portal**: wakaf (berdampak ke zakat di Fase 2)
**Terkait**: `docs/todos/2026-12-04-004-wakaf-budget-owner-maker-checker/` (specs, plan) ·
audit `docs/todos/2026-12-04-002-security-audit-full/plan.md` M6, L-m · checklist B6–B9, B12–B15

---

## Konteks

- Portal wakaf menulis master **Pemilik Anggaran** langsung ke `transaction.budgetowner` (M6 sudah menambah
  actor dari session, transaksi atomik, audit log). Tidak ada pemisahan maker/checker → melanggar B6.
- Zakat punya modul otorisasi matang (`apps_zakat/api-python/app/modules/finance/monitoring/authorization/`):
  transisi atomik, maker ≠ checker, idempotensi dispatch (S14), sweeper, branch scope (S1), error aman (M7).
  Kode itu **mencampur** inti generik dengan pengetahuan entity zakat: `_register_defaults()` mengimpor 14 modul,
  `HOLD_GUARDED_ENTITIES` + `_submit_guard` mengimpor `budget` secara statis, `ENTITY_AMOUNT_EXTRACTOR`
  menyebut entity zakat.
- Kedua portal adalah aplikasi terpisah (`apps_zakat/*`, `apps_wakaf/*`), masing-masing di-build dan di-bind-mount
  dari foldernya sendiri. Tidak ada paket Python/TS bersama saat ini.
- Migrasi `infra/db/migrations/otorisasi/*.sql` sudah portal-neutral (005/006 menulis "APPLY TO: mziss_laz, mziss_wakaf").
- User memutuskan (2026-12-04, L-m): maker-checker **penuh** untuk budget owner wakaf, dan meminta usulan
  apakah port dibuat generik serta cara mengurangi duplikasi.

## Keputusan

### D1 — Port generik: core + registry per portal
Modul otorisasi wakaf dibagi:
- **Core** (`schema.py`, `repo.py`, `service.py`, `router.py`): tidak mengimpor modul entity apa pun.
  Semua pengetahuan entity lewat registry: `_DISPATCHERS`, `_VALIDATORS` *(baru)*, `_SUBMIT_GUARDS`
  *(menggantikan `HOLD_GUARDED_ENTITIES` statis)*, `ENTITY_AMOUNT_EXTRACTOR`, `ENTITY_TRANSACTION_CODE`.
- **Registry portal** (`registry.py`): `register_defaults()` mendaftarkan entity portal itu (wakaf: `budget_owner`).

Perubahan core terhadap zakat (dijaga seminimal mungkin dan generik):
1. `_VALIDATORS[entity]` dipanggil di `save_and_submit`/`update_and_submit` sebelum guard & insert;
   payload ternormalisasi (allowlist key + snapshot `before` dari DB) yang disimpan.
2. `_SUBMIT_GUARDS[entity]` — entity ber-guard tidak pernah bypass limit (sama dengan aturan zakat untuk
   `HOLD_GUARDED_ENTITIES`).
3. `save_and_submit` menolak `entity_type` tanpa dispatcher terdaftar (400) — fail-closed; zakat saat ini
   meng-`AUTHORIZED`-kan tanpa efek (mis. `coa`, `kas` di `entity_config` tanpa dispatcher).

Aturan keamanan inti (maker ≠ checker, `FOR UPDATE` + `UPDATE … WHERE status RETURNING`, `claim_dispatch`,
`dispatched_at`, `DISPATCHED_OK`, sweeper 3 cabang, `safe_error`) di-port **tanpa perubahan**.

### D2 — Pengurangan duplikasi: copy-port + parity guard, bukan paket bersama (sekarang)
- **Fase 1 (fitur ini)**: core di-copy ke wakaf dengan struktur D1.
- **Fase 2 (todo terpisah)**: refactor zakat ke struktur core+registry yang sama (pindahkan
  `_register_defaults`, guard anggaran, extractor zakat ke `registry.py` zakat; adopsi 3 perubahan core).
  Lalu tambah parity guard: `scripts/check-otorisasi-core-parity.sh` + test di `test.sh` kedua api-python
  yang membandingkan `sha256` file core zakat vs wakaf. Perubahan core wajib menyentuh kedua portal dalam
  satu commit. Pola sama untuk FE (`types/authorization.ts`, `StatusBadge.vue`, view monitoring) dan BFF
  (bagian generik `monitoring.py`; per-entity hanya `_ENTITY_MENU`).
- **Fase 3 (opsional)**: paket bersama (`packages/isf-otorisasi`) bila jumlah entity/portal bertambah.

### D3 — RBAC submit wakaf memakai sub-key yang sudah ada
`_ENTITY_MENU` BFF wakaf memetakan `(entity_type, payload.action)` → `(menu_key, aksi)`:
`create→(finance.parameter.budget_owner.create, tambah)`, `edit→(….edit, edit)`, `delete→(….delete, hapus)`.
Izin efektif wakaf tidak berubah dari endpoint langsung lama; FE (`auth.hasMenu(sub-key)`) dan BFF memakai
sumber yang sama. Entity/aksi tak dikenal → 403. Approve/reject: `finance.monitoring.authorization` aksi `edit`.

### D4 — Jalur tulis langsung dihapus, bukan disembunyikan
`POST/PUT/DELETE …/pemilik-anggaran` dihapus di BFF **dan** api-python wakaf. Satu-satunya penulis
`transaction.budgetowner`/`budgetownerhierarchy` adalah dispatcher `budget_owner`.

### D5 — API budget owner wakaf diselaraskan ke zakat
Path `budget-owner` dan field English (`owner_id`, `owner_code`, `owner_name`, `parent_owner_id`) — aturan #11,
memungkinkan dispatcher/renderer payload identik antar portal, sekaligus memperbaiki FE path mismatch (T1)
dan cek anggaran dengan kolom salah (T2).

## Alternatif yang Ditolak

| Alternatif | Alasan ditolak |
|---|---|
| Copy zakat apa adanya (dengan `_register_defaults` zakat dipangkas) | Cepat, tetapi tiap entity baru menyentuh core; drift zakat↔wakaf tidak terdeteksi; impor statis guard anggaran tak relevan di wakaf |
| Paket Python bersama sekarang | Butuh perubahan build context Dockerfile/compose kedua portal + rebuild image (larangan brief, risiko deploy); manfaat baru terasa setelah ≥2 portal × banyak entity |
| Satu api-python melayani dua portal (DB dipilih per tenant) | Perubahan arsitektur besar; melanggar topologi "2 portal × 2 DB" saat ini |
| Hanya gerbang UI (sembunyikan tombol) + approval di BFF | Tidak memenuhi B6; api-python tetap menerima tulis langsung |
| RBAC ikut zakat (key induk + aksi) | Mengubah izin efektif wakaf tanpa audit peran; zakat sendiri inkonsisten (UI sub-key, BFF key induk — T5) |

## Konsekuensi

**Positif**
- Wakaf mendapat maker-checker dengan seluruh hardening zakat (S1, S14, M7, L-i) sejak hari pertama.
- Entity wakaf berikutnya = registry + `_ENTITY_MENU` + seed `entity_config`, tanpa menyentuh core.
- Validator saat submit + snapshot `before` membuat checker melihat data server (bukan klaim client) dan
  menolak submission yang pasti gagal lebih awal — dapat dibawa ke zakat di Fase 2.

**Negatif / biaya**
- Sampai Fase 2 selesai, core wakaf berbeda dari zakat (3 perubahan D1) — risiko drift, dicatat di sini.
- Proses bisnis wakaf berubah: perubahan Pemilik Anggaran butuh supervisor kedua.
- Deploy wakaf butuh urutan DB → kode (schema `otorisasi` harus ada lebih dulu).
- Inkonsistensi RBAC zakat (T5) dibiarkan sampai Fase 2.

## Kepatuhan

- Menambah, bukan bertentangan dengan, ADR lama `docs/todos/2026-06-15-001-buat-anggaran-baru/adr-001`
  (revisi/hapus anggaran zakat bypass otorisasi) — keputusan itu khusus anggaran zakat.
- Nilai frozen tetap: `entity_type='budget_owner'`, `module='keuangan'`, status lifecycle, penanda
  `DISPATCHED_OK` / `PERLU_CEK_MANUAL`.
