# Specs — PWA Gelombang 2: Otorisasi nyaman di HP (#19)

**Portal:** Zakat dulu (`apps_zakat/web-vue`), mirror Wakaf bersama gelombang 1
**Layer:** web-vue saja — tanpa bff-api, api-python, DB, menu/seed (endpoint yang dipakai sudah ada)
**Analisis:** [README.md](README.md) · **Issue:** #19 (induk #17) · **Dasar:** gelombang 1 [specs.md](specs.md)

## Tujuan

Supervisor bisa melihat antrean, membuka detail, lalu **Otorisasi / Tolak** submission dari HP
(375×812) tanpa scroll horizontal halaman. Tampilan `≥ lg` (1024px) **tidak berubah**.

## Non-goal

- Web Push (#20), dashboard HP (#33), passkey (#21)
- Mengubah aturan bisnis maker-checker, endpoint, atau payload request
- `SubmissionHistoryView` (hanya ikut membaik karena memakai drawer yang sama)

## Invariant (wajib dipertahankan)

- I4 RBAC: aksi hanya untuk `isSelectable()` = `PENDING` **dan** `canDecideEntity(entity_type, auth.menuActions)`.
  Baris `PROCESSING` / tidak berwenang tidak bisa dipilih; drawer menampilkan teks "tidak berwenang".
- Auto-refresh 5 detik selama ada baris `isActivelyProcessing`; refresh `silent` mempertahankan pilihan.
- Pagination di atas daftar (kartu maupun tabel); teks "Showing X–Y of Z submission".
- Tolak (satuan & massal) wajib alasan; tombol konfirmasi nonaktif bila kosong.
- Async feedback: loading + toast sukses/gagal (sudah ada — jangan dihilangkan).
- Tanggal via `dmy()` / `dmyt()`; tanpa `alert`/`confirm`/`console.log`; Tailwind tanpa inline style.

## Breakpoint

Pakai `useBreakpoint().isDesktop` (`min-width: 1024px`, dari gelombang 1) agar konsisten dengan app shell:
`isDesktop` → tabel lama apa adanya; `!isDesktop` → kartu. Render salah satu (`v-if`), bukan keduanya.

## C. `AuthorizationView.vue` (worker `pwa-authz-list`)

### C1. Filter di HP
Toolbar filter tetap (Dari/Sampai Tanggal, Jenis Input). Di `!isDesktop` field ditumpuk penuh lebar
(`grid grid-cols-2` untuk tanggal, jenis input lebar penuh) — tidak boleh melebar > viewport.

### C2. Daftar kartu (`!isDesktop`)
Satu kartu per submission (`<ul>`/`<li>` atau `role="list"`), isi:
- Baris 1: checkbox (target sentuh ≥ 44px; nonaktif + `title` alasan untuk baris tidak bisa dipilih), `entity_label`, `StatusBadge`
- Baris 2: badge operasi (CREATE/EDIT/DELETE, warna sama dengan tabel) bila ada · cabang · inputer
- Baris 3: ringkasan `summaryFor()` non-aksi, maksimal 3 item, teks `truncate`
- Baris 4: `dmyt(submitted_at)` kiri, total `rowTotal()` kanan tebal, level `x/y`
- Ketuk area kartu (selain checkbox) → `openDetail(row)`; kartu adalah tombol yang bisa di-fokus keyboard
  (tombol "Lihat Detail" boleh tetap ada sebagai elemen eksplisit, `aria-label` menyebut nomor submission)
- Di atas daftar: checkbox "Pilih semua" (logika `toggleAll` sama)
- State kosong / memuat sama dengan tabel

### C3. Bar aksi massal (HP)
Saat `selectedRows.length > 0` di `!isDesktop`: bar `fixed` di atas navigasi bawah
(`bottom-[calc(3.5rem+env(safe-area-inset-bottom))]`, `z-30`/`z-40` di bawah drawer `z-50`),
berisi "N dipilih", **Otorisasi (N)**, **Tolak (N)** (tinggi ≥ 44px). Tolak membuka input alasan +
**Konfirmasi** (nonaktif tanpa alasan). Logika `bulkApprove`/`bulkReject` tidak berubah. Tambah padding bawah
daftar agar kartu terakhir tidak tertutup bar. Desktop tetap memakai bar di toolbar seperti sekarang.

### C4. Deep link `?id=<submission_id>`
- Saat mount, bila `route.query.id` angka bulat positif → `openDetail({ id })` (GET
  `/api/finance/monitoring/authorization/submission/{id}`) — **tidak** bergantung pada baris ada di halaman/filter.
  Gagal (404/403/lainnya) → toast "Submission tidak ditemukan atau Anda tidak berwenang", query dibersihkan.
- Membuka detail dari daftar → `router.replace({ query: { ...route.query, id } })`; menutup drawer
  (close/approved/rejected) → `router.replace` tanpa `id`. Watch `route.query.id` agar back/forward konsisten.
- `openDetail` hanya butuh `id`; ubah signature menjadi `openDetail(id: number)`.
- Login ulang: guard sudah menyimpan `to.fullPath` sebagai `redirect` dan `safeRedirect` mempertahankan query
  — cukup diverifikasi di E2E, tidak perlu ubah guard.

## D. `SubmissionDetailDrawer.vue` + payload renderer (worker `pwa-authz-detail`)

### D1. Layar penuh di HP
Di `< lg`: panel memenuhi viewport (`inset-0`, tanpa `p-4` luar, tanpa rounded, tinggi `100dvh`), backdrop
tetap. `≥ lg`: kelas sekarang persis (`max-w-2xl` / `max-w-7xl`, `max-h-[90vh]`, `rounded-xl`, `p-4`).
Gunakan prefix responsif Tailwind (`max-lg:` / `lg:`) — tidak perlu JS. Drawer `z-50` menutupi navigasi bawah.

### D2. Header & meta
Padding `px-4` di HP (`lg:px-6`). Meta Inputer/Cabang/Disubmit: `grid-cols-2` di HP (`lg:grid-cols-4` seperti
sekarang). Tombol tutup target ≥ 44px.

### D3. Aksi sticky bawah
Footer aksi tetap di bawah layar (sudah `shrink-0` di flex column) + `pb-[calc(1rem+env(safe-area-inset-bottom))]`
di HP. Tombol **Otorisasi** / **Tolak** / **Konfirmasi Tolak** / **Batal** tinggi ≥ 44px. Saat form tolak dibuka,
textarea mendapat fokus. Alasan tolak tetap wajib. Teks "tidak berwenang" tetap untuk `!canDecide`.

### D4. Body & payload renderer di 375px
Body scroll vertikal saja. Audit **semua** `components/authorization/payload/*.vue` + `GenericPayload.vue` + tabel item
generik di drawer:
- `dl`/grid ber-kolom tetap (`grid-cols-2/3/4`) → `grid-cols-1 sm:grid-cols-2` dst. dengan nilai `≥ lg` sama seperti sekarang
- `px-6` → `px-4 lg:px-6`
- Tabel lebar tetap boleh scroll horizontal **di dalam wadahnya** (`overflow-x-auto`), bukan halaman
- Nilai panjang (nomor rekening, nama, catatan) `break-words` / `min-w-0`
Tidak mengubah isi/logika renderer, hanya kelas layout.

## E. E2E (`testing/ui-e2e/scenarios/`, read-only, data sintetis via `page.route`, user `adm`)

Ikuti pola `authorization-detail-transactions.mjs` (mock daftar & detail; approve/reject dicegat dan dijawab mock 200 —
**tidak boleh** menulis DB).
- `authorization-mobile-list.mjs` (worker list), tag `authorization`, `mobile`, `pwa`: 375×812 → kartu tampil, tanpa scroll
  horizontal halaman, baris PROCESSING checkbox nonaktif, pilih 2 PENDING → bar aksi tampil → Otorisasi mengirim
  `bulk/approve` dengan 2 id; Tolak tanpa alasan nonaktif; ketuk kartu → URL berisi `?id=`; buka `?id=<n>` langsung →
  dialog detail terbuka; tutup → `id` hilang dari URL. 1280×800 → tabel (header "Jenis") tampil, kartu tidak ada.
- `authorization-mobile-detail.mjs` (worker detail), tag `authorization`, `mobile`, `pwa`: 375×812 untuk beberapa entity
  (mis. penghimpunan, penyaluran, coa, bank, donor, hc_zis_upload) → dialog lebar = viewport, tombol Otorisasi & Tolak
  terlihat di viewport tanpa scroll, `scrollWidth ≤ clientWidth` pada dokumen, Tolak → Konfirmasi nonaktif sampai alasan
  diisi → kirim `reject` dengan notes. 1280×800 → panel tidak selebar viewport (desktop tidak berubah).

## Kriteria Selesai

- Approve & tolak (satuan dan massal) berhasil di 375×812 tanpa scroll horizontal halaman
- Deep link `?id=` membuka detail, juga setelah login ulang (redirect)
- `≥ lg` visual & perilaku sama seperti sebelum perubahan
- `vue-tsc --noEmit` dan `vite build` lulus; kedua skenario E2E + `mobile-shell` + `authorization-detail-transactions` PASS
