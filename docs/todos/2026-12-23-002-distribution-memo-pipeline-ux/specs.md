# Specs: Perbaikan UX Kanban "Posisi Penyaluran per Memo"

Portal: zakat (wakaf tidak punya kanban ini)
Domain: distribution (dashboard `/distribution`, widget `MemoPipelineKanban`)
Tipe: Dashboard widget read-only (bukan halaman laporan: **auto-load tetap boleh**, tanpa export)
Legacy Ref: — (penyempurnaan fitur yang sudah ada)
Slug: `distribution-memo-pipeline-ux` · Tanggal: 2026-12-23

## Tujuan

Kanban saat ini menyembunyikan memo yang paling perlu ditindaklanjuti: kolom dibatasi 50 kartu
terbaru, filter tanggal memo menyembunyikan memo tahun lalu yang belum selesai, dan kartu tidak
menunjukkan sisa/umur/anomali secara jelas. Target: operator penyaluran langsung melihat **apa yang
macet, berapa nilainya, dan sejak kapan**.

## Data acuan (mziss_laz_dev, 2026-12-23)

| Tahap | Memo 2026 | >90 hari | Memo 2024–2025 (tersembunyi) |
|---|---|---|---|
| memo | 245 (Rp 47,98 M) | 137 | 359 (Rp 255,9 M) |
| partial | 66 (Rp 22,41 M) | 59 | 163 |
| awaiting_lpj | 0 | – | 1 |
| done | 197 (13 lebih realisasi) | – | 574 (55 lebih realisasi) |

## Keputusan

| # | Keputusan |
|---|---|
| 1 | **Tanpa** menu key baru, tanpa seed, tanpa migrasi DB/DWH. RBAC tetap `require_any_menu(memo-regular, memo-non-regular)` + pemaksaan `memo_type` + kunci cabang single-branch (pola BFF yang ada). |
| 2 | Parameter `mode`: `open` (**default**) = tahap memo/partial/awaiting_lpj **tanpa batas tanggal**; tahap done tetap dibatasi `date_from`–`date_to` (tanggal memo). `range` = perilaku lama (semua tahap dibatasi tanggal). |
| 3 | Urutan kolom default: memo/partial/awaiting_lpj = `oldest`; done = `newest`. Urutan per kolom bisa diganti di UI (`oldest` / `newest` / `amount` = nilai sisa terbesar, untuk done = nilai memo terbesar). |
| 4 | "Lihat semua N" membuka **modal daftar per tahap di dashboard** (paginasi server), bukan halaman daftar memo — halaman memo terpisah per jenis (rutin/non rutin) dan tidak punya filter tahap. Klik baris → modal detail yang sudah ada. |
| 5 | Ringkasan (4 tile, bisa diklik sebagai filter toggle): **Sisa belum direalisasi** (memo+partial), **Memo > 90 hari** (memo+partial), **Menunggu LPJ**, **Lebih realisasi** (realized > memo_amount, semua tahap dalam hasil). Angka ringkasan **mengabaikan** toggle `aged_only`/`over_realized_only` (agar tile lain tidak jadi 0), tapi mengikuti mode/tanggal/jenis/cabang/search. |
| 6 | Umur bertingkat (hanya memo/partial): ≤30 tanpa badge · 31–60 "> 30 hari" (netral) · 61–90 "> 60 hari" (amber) · >90 "> 90 hari" (merah). |
| 7 | Kolom Menunggu LPJ menampilkan `lpj_pending_days` = `CURRENT_DATE − MIN(realizationdate)` dari realisasi uang muka (`statusreceivables='Y'`) yang LPJ-nya belum diterima. |
| 8 | Kolom Selesai **diciutkan** default di desktop (lebih sempit, 5 kartu teratas + angka); tombol "Bentangkan/Ciutkan". |
| 9 | Search nomor/perihal (`ILIKE`, maks 100 karakter, parameter bind) + toggle "Hanya > 90 hari". |
| 10 | Tetap tanpa drag-and-drop (tahap diturunkan dari data realisasi). |
| 11 | (2026-12-23, setelah uji data) Mode `open` punya batas bawah **`open_since`** (opsional, ISO) untuk tahap belum selesai: tanpa batas, kolom terisi memo legacy sejak 2013 (1.303 memo + 829 sebagian, sisa Rp 614 M). UI default **1 tahun terakhir**, tombol cepat "1 tahun terakhir" / "Tahun berjalan"; kosongkan tanggal = semua. Tidak dibatasi 366 hari. Response menggemakan `open_since`. |
| 12 | (2026-12-24, review user: "komponen terlalu banyak") **UI minimal**: toolbar = Periode (preset `1 tahun terakhir` default / `Tahun berjalan` / `Tahun lalu` / `Semua tahun`) + Jenis + refresh. Preset berbatas → `mode=range`; `Semua tahun` → `mode=open` tanpa `open_since`, kolom Selesai 1 tahun terakhir. **Tanpa pencarian** (user: tidak perlu di dashboard), tanpa toggle mode/kolom tanggal, tanpa urutan per kolom (urutan hanya di modal "Lihat semua"), kolom Selesai selalu ringkas (5 kartu). Ringkasan = satu baris + 2 chip filter (> 90 hari, lebih realisasi). Kartu 4 baris (jumlah realisasi pindah ke detail). API tetap mendukung `search`/`open_since`/`sort` (kompatibel, dipakai E2E). |
| Di luar cakupan | Status "ditutup" untuk memo legacy 2024–2025 yang tidak akan direalisasi — perlu keputusan bisnis terpisah. |

## API

### api-python `GET /distribution/dashboard/memo-pipeline` (diperluas, kompatibel mundur)

Query baru (semua opsional):

| Param | Nilai | Default |
|---|---|---|
| `mode` | `open` \| `range` | `open` |
| `search` | str ≤100 | – |
| `aged_only` | bool | false — hanya memo/partial `age_days > 90`; kolom awaiting_lpj/done tetap tampil apa adanya |
| `over_realized_only` | bool | false — semua kolom hanya `realized_amount > memo_amount` |

`date_from`/`date_to` tetap wajib (dipakai kolom done, dan semua kolom di mode `range`); batas 366 hari tetap.
Nilai di luar allowlist → 422 `VALIDATION_ERROR`.

Response tambahan:

```jsonc
{
  "mode": "open",
  "date_from": "...", "date_to": "...", "item_limit": 50,
  "summary": {
    "open_count": 311, "open_remaining_amount": 0.0,   // memo + partial
    "aged_count": 196,                                  // memo + partial, age_days > 90
    "awaiting_lpj_count": 1,
    "over_realized_count": 13
  },
  "stages": [{
    "stage": "memo", "label": "Memo",
    "count": 0, "total_amount": 0.0,
    "remaining_amount": 0.0,        // SUM(GREATEST(memo_amount - realized_amount, 0))
    "aged_count": 0,
    "default_sort": "oldest",
    "items": [{
      "...field lama...": "",
      "remaining_amount": 0.0,
      "realized_pct": 0.0,          // 0..∞ dibulatkan 1 desimal; 0 bila memo_amount <= 0
      "over_realized": false,
      "lpj_pending_days": null      // int bila ada uang muka belum LPJ
    }]
  }]
}
```

### api-python `GET /distribution/dashboard/memo-pipeline/stage/{stage}` (baru)

- `stage` ∈ `memo|partial|awaiting_lpj|done` (lainnya → 422).
- Query: filter yang sama (`mode`, `date_from`, `date_to`, `memo_type`, `branch_code`, `search`, `aged_only`, `over_realized_only`) + `sort` (`oldest|newest|amount`, default sesuai tahap) + `page` (≥1) + `page_size` (1–100, default 25).
- Response: `ok({"rows": [MemoPipelineCard...], "pagination": {page, page_size, total, total_pages}})` — ikuti bentuk list `realization_memo` (`useMemoList` membaca `res.rows` + `res.pagination.page_size`).
- Kartu di mode kanban untuk ganti sort per kolom memakai endpoint ini dengan `page=1&page_size=50`.

### Implementasi SQL (service.py)

- Satu CTE `staged` (pola sekarang) + kolom `remaining_amount`, `over_realized`, `lpj_pending_days`, `age_days`.
- Filter mode: `WHERE (stage <> 'done' AND $mode='open') OR (memo_date BETWEEN $1 AND $2)` — susun dengan placeholder `$n`, **tanpa** interpolasi input. Optimasi boleh (mis. base CTE `realmemodate <= $2` untuk mode open), selama hasil sama.
- `ORDER BY` dari **allowlist** dict (`{'oldest': 'memo_date ASC, realmemoid ASC', ...}`) — tidak pernah string dari user.
- Summary: query agregat terpisah atau window, dihitung **sebelum** filter flag.
- `classify_stage` tetap sumber kebenaran; test sinkron SQL↔Python dipertahankan. `CAST(...)`, bukan `::`.

### BFF `apps_zakat/bff-api/app/modules/distribution/dashboard.py`

- `GET /api/distribution/dashboard/memo-pipeline` — teruskan param baru setelah validasi allowlist ringan (mode, bool, search max_length=100).
- `GET /api/distribution/dashboard/memo-pipeline/stage/{stage}` (baru) — RBAC + `_allowed_memo_type` + kunci cabang single-branch **identik** dengan endpoint kanban (ekstrak helper `_build_params(request, ...)` agar tidak duplikasi). Daftarkan sebelum route `{memo_id}` bila perlu (path beda jumlah segmen, tapi tetap urutkan aman).

## UI (`apps_zakat/web-vue/src/modules/distribution/components/dashboard/`)

| File | Perubahan |
|---|---|
| `types.ts` | Tipe baru (`PipelineMode`, `StageSort`, `MemoPipelineSummary`, field kartu/kolom baru), `agingTier(card)` helper, konstanta ambang 30/60/90. |
| `useMemoPipeline.ts` | State `mode`, `search` (debounce 400 ms), `agedOnly`, `overRealizedOnly`; guard request basi (pola `latestRequest`); ganti sort per kolom → fetch kolom itu saja. |
| `MemoPipelineSummary.vue` (baru) | 4 tile tombol (`aria-pressed`), klik = toggle filter (Sisa → tanpa filter/fokus, >90 → `agedOnly`, Lebih realisasi → `overRealizedOnly`, Menunggu LPJ → scroll/fokus kolom). Skeleton & error sendiri. |
| `MemoPipelineKanban.vue` | Toolbar: segmented Mode ("Belum selesai" / "Rentang tanggal"), DateField berlabel "Periode memo selesai" di mode open, Jenis, search, toggle >90, refresh. Kolom: header menampilkan sisa (memo/partial) atau total (lainnya), sort `Select` kecil per kolom, footer "Lihat semua N". Grid desktop `lg:grid-cols-[repeat(3,minmax(0,1fr))_minmax(0,0.65fr)]` saat done diciutkan. |
| `MemoPipelineCard.vue` (baru, ekstrak) | Nomor + jenis, perihal, cabang · tanggal, progress + "65% · sisa Rp…", "3× realisasi", badge umur bertingkat, "Lebih realisasi" (merah), "LPJ tertunda N hari", "Ada pengembalian". |
| `MemoPipelineStageModal.vue` (baru) | `Modal.vue` + toolbar (sort) + **Paginator di atas** "Menampilkan X–Y dari Z" + DataTable lazy (tanpa `:paginator`), 25 baris default; tanggal via `dmy()`; klik baris → `MemoPipelineDetailModal`. |
| `MemoPipelineDetailModal.vue` | Tambah badge "Lebih realisasi" bila realized > memo; selebihnya tetap. |

Aturan proyek: `<script setup lang="ts">`, Lucide, Tailwind (tanpa inline style — lebar progress tetap via bucket kelas), `api` dari `shared/api/client.ts`, toast error + `finally` reset loading, tanpa `alert/confirm/console.log`. Mobile: kolom tetap scroll horizontal; tile ringkasan grid 2×2.

## Test

- pytest `api-python/tests/test_distribution_memo_pipeline.py`: validasi param baru (422), mode open tidak memfilter tanggal tahap non-done (cek SQL/params), allowlist sort, summary mengabaikan flag, `over_realized`/`remaining`/`realized_pct`, endpoint stage + paginasi, scope cabang.
- E2E `testing/api-e2e/e2e-distribution-memo-pipeline-ux.sh` (via BFF :7000, user HADI all-branch + RAIS single-branch bila punya menu memo; tanpa password di file — baca env).
- `vue-tsc --noEmit`; QA browser di `https://isf-zakat.ekyqmp.easypanel.host/distribution`.

## Keamanan

- Tidak ada interpolasi input ke SQL (search/sort/mode/stage via bind atau allowlist).
- Endpoint stage tidak boleh melonggarkan RBAC/branch dibanding endpoint kanban (user single-branch dikunci, user satu jenis menu dikunci `memo_type`).
- Tidak ada data sensitif baru (mustahiq tetap hanya di detail yang sudah ada).
