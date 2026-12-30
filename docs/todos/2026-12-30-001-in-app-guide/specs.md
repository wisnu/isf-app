# Specs: Panduan Kontekstual di Halaman (In-App Guide)

Portal: zakat (pilot) → wakaf (mirror, setelah pilot disetujui)
Domain: lintas modul (shell `app/` + `shared/`); konten per modul
Tipe: fitur UI baru — **frontend-only** pada fase 1 (tanpa DB, tanpa BFF)
Legacy Ref: — (fitur baru)
Slug: `in-app-guide` · Tanggal: 2026-12-30 · Status: **PILOT DIIMPLEMENTASI di branch `fix/in-app-guide` (belum merge) — lihat §Hasil implementasi; sisa keputusan di §Pertanyaan terbuka**
Asal tugas: 20261230-01 (Inspektur-wisnudev-server)

## Keputusan (final dari user, 2026-12-30)

| # | Keputusan |
|---|---|
| 1 | Pustaka = **opsi A** (buatan sendiri di atas `@floating-ui/vue` + reka-ui). driver.js tetap cadangan hanya bila spike tahap 0 gagal (perlu konfirmasi ulang user sebelum beralih). |
| 2 | Status "sudah dilihat" = **localStorage saja** (fase 1). Sinkron server (fase 2) tidak dikerjakan sekarang. |
| 3 | Pilot = **P0 (shell) + P1 (Input Penghimpunan) + P2 (Otorisasi)**. P3 (laporan) tidak termasuk pilot. |

## Tujuan

Petunjuk penggunaan muncul **langsung di halaman**, menempel pada elemen UI, bukan dokumen terpisah.
Dua bentuk, satu mesin:

1. **Tur halaman** — rangkaian langkah (popover bernomor "2 dari 6") yang menyorot elemen
   berurutan: toolbar, filter, tombol Tambah, kolom wajib, tombol Simpan/Ajukan.
2. **Petunjuk ditempat (hint)** — ikon ⓘ kecil di samping label/field yang membuka popover singkat,
   selalu tersedia, tidak berurutan (mis. "Tanggal Aktual = tanggal uang diterima, bukan tanggal input").

MkDocs `docs/panduan/` tetap ada sebagai panduan lengkap; panduan di halaman hanya menjawab
"apa ini & apa yang harus saya lakukan di sini", lalu boleh menautkan ke MkDocs untuk detail.

## Temuan dari codebase (dasar rancangan)

| Temuan | Lokasi | Dampak ke rancangan |
|---|---|---|
| reka-ui `1.0.0-alpha.11` sudah dipakai untuk Tooltip/Dialog; `@floating-ui/vue 1.1.11` sudah ada sebagai dependensi transitif reka-ui | `package-lock.json`, `shared/components/Tooltip.vue` | Tur bisa dibangun di atas primitive yang sudah ada **tanpa dependensi runtime baru** |
| Belum ada `PopoverRoot` dipakai di mana pun | `grep PopoverRoot src` = 0 | Hint memakai reka-ui Popover (baru dipakai, tapi pustaka sama) |
| Rantai dialog pasca-login sudah berurutan: passkey → push → pengumuman (gate di template `App.vue`) | `app/App.vue:35-80, 140-143` | Tur otomatis **harus antre setelah** pengumuman habis; jangan pernah tumpang tindih |
| Preferensi per user lokal memakai `localStorage` + Pinia (pola `favorites.store.ts`, kunci `isf-sidebar-favorites`) | `app/stores/favorites.store.ts` | Status "sudah dilihat" fase 1 mengikuti pola ini |
| Hak akses UI = `auth.menuActions[menu_key]` (`view/tambah/edit/hapus/detail`) via `usePermission()`; kode role (`ACC`, `KEU`, `DIST`, …) berbeda arti antar-tenant | `shared/composables/usePermission.ts`, `auth.store.ts` | Penyaringan konten per "role" dilakukan lewat **menu_key + action**, bukan kode role |
| Semua route bernama + `meta.menu_key` (≈247 route di 6 modul) | `modules/*/routes.ts` | Konten panduan dikunci ke **nama route** |
| Tidak ada i18n; seluruh teks UI berbahasa Indonesia | `package.json` (tanpa vue-i18n) | Tanpa i18n (lihat §i18n) |
| `data-testid` hanya dipakai sporadis (10 tempat); `testing/ui-e2e/` Playwright aktif | `src/**`, `testing/ui-e2e/` | Atribut penanda baru `data-guide` terpisah dari `data-testid`; e2e perlu cara mematikan tawaran tur |
| Layout HP: sidebar di drawer, `AppBottomNav`; `useBreakpoint().isDesktop` | `App.vue`, `shared/composables/useBreakpoint.ts` | Langkah boleh dibatasi `desktop`/`mobile`; langkah yang targetnya tak terlihat dilewati |
| web-vue Zakat dan Wakaf adalah dua salinan kode terpisah | `apps_zakat/web-vue`, `apps_wakaf/web-vue` | Mesin disalin ke wakaf; konten per portal |

## Perbandingan opsi pustaka

| Opsi | Lisensi | Kelebihan | Kekurangan | Nilai |
|---|---|---|---|---|
| **A. Buatan sendiri di atas `@floating-ui/vue` + reka-ui** (Popover untuk hint, overlay + floating card untuk tur) | MIT (sudah ada di tree) | Nol dependensi runtime baru; gaya 100% token Tailwind (`bg-surface`, `text-muted`, dark mode); kontrol penuh a11y, gate pasca-login, filter `menuActions`, HP; konsisten dengan aturan stack hibrida | ±400–600 baris kode untuk dirawat (overlay sorot, scroll-into-view, reposisi saat resize, fokus) | **Dipilih (keputusan #1)** |
| B. driver.js | MIT | Matang, kecil (~5 KB gz), sorot + overlay siap pakai, tanpa dependensi | Vanilla JS + CSS sendiri → harus menimpa gaya agar sesuai token/dark mode; konten HTML string (risiko XSS bila nanti konten dari DB); logika filter role/route tetap harus dibuat sendiri | Cadangan bila spike A gagal |
| C. Shepherd.js / Intro.js | **AGPL-3.0 + lisensi komersial** (verifikasi ulang sebelum dipakai) | Fitur lengkap | Lisensi tidak cocok untuk aplikasi tertutup tanpa membeli lisensi; gaya bawaan bentrok dengan PrimeVue unstyled | Tolak |
| D. v-onboarding / vue-tour | MIT | Komponen Vue | vue-tour era Vue 2 & tidak dirawat; v-onboarding komunitas kecil, ketergantungan tambahan | Tolak |

Alasan A: bagian tersulit (posisi elemen mengambang, flip/shift, autoUpdate) sudah diselesaikan oleh
`@floating-ui/vue` yang **sudah** terpasang; sisanya (filter per route/role, penyimpanan status,
antre dengan dialog login) tetap harus ditulis sendiri walaupun memakai driver.js.
`@floating-ui/vue` cukup dijadikan dependensi langsung di `package.json` (versi sama) agar tidak
bergantung pada dependensi transitif.

## Arsitektur

```mermaid
flowchart LR
  subgraph Konten["Konten (TS, di repo)"]
    G1["modules/finance/guides/*.guide.ts"]
    G2["modules/*/guides/*.guide.ts"]
    GS["app/guides/shell.guide.ts"]
  end
  REG["shared/guide/registry.ts<br/>import.meta.glob → Map(route name → GuideDef)"]
  STORE["app/stores/guide.store.ts<br/>(Pinia) aktif, langkah, progres"]
  PROG["localStorage<br/>isf-guide:{tenant}:{username}"]
  TOUR["shared/components/guide/GuideTour.vue<br/>(overlay + kartu langkah)"]
  HINT["shared/components/guide/HelpHint.vue<br/>(ⓘ + reka Popover)"]
  BTN["layouts/GuideMenu.vue<br/>(tombol ? di AppHeader)"]
  APP["App.vue<br/>gate pasca-login"]
  G1 & G2 & GS --> REG --> STORE
  STORE <--> PROG
  STORE --> TOUR
  BTN --> STORE
  APP --> STORE
  HINT -. konten inline/registry .-> REG
```

### Struktur file (rencana; belum dibuat)

```
src/shared/guide/
  types.ts            ← GuideDef, GuideStep, GuideAudience
  registry.ts         ← muat semua *.guide.ts (import.meta.glob, eager), index per route name
  visibility.ts       ← fungsi murni: filter langkah per menuActions/breakpoint/target ada
src/app/stores/guide.store.ts   ← state tur aktif + progres (localStorage)
src/shared/components/guide/
  GuideTour.vue       ← overlay sorot + kartu langkah (floating-ui)
  HelpHint.vue        ← ikon ⓘ + reka Popover
src/layouts/GuideMenu.vue        ← tombol "?" di AppHeader
src/app/guides/shell.guide.ts    ← tur kerangka aplikasi (rail, sidebar, favorit, header)
src/modules/<domain>/guides/<route-name>.guide.ts   ← konten per halaman
```

### Model konten

```ts
// shared/guide/types.ts
export interface GuideAudience {
  /** Wajib punya menu ini (default: menu_key route). */
  menu_key?: MenuKey
  /** Wajib punya salah satu aksi ini di menu tsb (mis. ['edit'] = approver Otorisasi). */
  actions?: Array<'view' | 'tambah' | 'edit' | 'hapus' | 'detail'>
}

export interface GuideStep {
  /** Nilai atribut data-guide pada elemen target; kosong = kartu di tengah layar (intro/penutup). */
  target?: string
  title: string                      // teks UI, Bahasa Indonesia
  body: string                       // plain text, dirender {{ }} + whitespace-pre-line (tanpa v-html)
  placement?: 'top' | 'bottom' | 'left' | 'right'
  audience?: GuideAudience           // langkah khusus role tertentu
  only?: 'desktop' | 'mobile'
  /** Tautan opsional ke MkDocs (path relatif situs panduan). */
  more?: string
}

export interface GuideDef {
  id: string                         // = route name, mis. 'finance-monitoring-authorization'
  version: number                    // naikkan bila isi berubah berarti → ditawarkan lagi
  title: string
  audience?: GuideAudience
  steps: GuideStep[]
  hints?: Record<string, { title?: string; body: string; more?: string }>  // kunci = id hint
}
```

Contoh (ilustrasi, bukan konten final):

```ts
// modules/finance/guides/finance-monitoring-authorization.guide.ts
export default {
  id: 'finance-monitoring-authorization',
  version: 1,
  title: 'Otorisasi Transaksi',
  steps: [
    { title: 'Antrean persetujuan', body: 'Halaman ini berisi pengajuan yang menunggu persetujuan Anda…' },
    { target: 'auth.status-filter', title: 'Status', body: '"Menunggu" bisa disetujui. "Diproses" sedang diposting sistem dan tidak bisa dicentang.' },
    { target: 'auth.row-checkbox', title: 'Pilih beberapa sekaligus', body: '…', audience: { actions: ['edit'] } },
    { target: 'auth.bulk-approve', title: 'Otorisasi / Tolak', body: '…', audience: { actions: ['edit'] } },
    { target: 'auth.detail-button', title: 'Lihat detail', body: 'Periksa isi pengajuan sebelum menyetujui.' },
  ],
} satisfies GuideDef
```

**Keputusan desain konten**
- Konten = **file TypeScript di repo**, satu file per route bernama, ditinjau bersama kode UI
  (target `data-guide` & konten berubah dalam satu commit). `satisfies GuideDef` memberi type-check.
- **Plain text** saja (sama dengan keputusan Pengumuman #6) — tidak ada `v-html`, jadi tidak ada risiko XSS
  bila suatu hari konten dipindah ke DB.
- Per role = **per menu_key + action** (`auth.menuActions`), bukan kode role: maker (punya `tambah`) dan
  checker (punya `edit` di `finance.monitoring.authorization`) melihat langkah berbeda dari satu definisi.
- Teks memakai istilah layar yang sama persis dengan label tombol/kolom.

### Penandaan elemen target

- Atribut **`data-guide="<prefix>.<nama>"`** (kebab/dot, English, mis. `fund-collection.donor`,
  `auth.bulk-approve`). Terpisah dari `data-testid` supaya refactor test tidak memutus panduan dan sebaliknya.
- Elemen dicari dengan `document.querySelector('[data-guide="…"]')` **saat langkah dimulai** (bukan saat
  tur dibuat), lalu `scrollIntoView({ block: 'center' })` sebelum diposisikan.
- Komponen PrimeVue (DataTable, Dialog): pasang atribut pada pembungkus `<div>` atau lewat `pt`
  (mis. `:pt="{ header: { 'data-guide': 'x' } }"`); untuk baris dinamis tandai **baris pertama** saja.
- Langkah yang targetnya tidak ada (tersembunyi `v-if` karena role, tabel kosong, layar HP) **dilewati otomatis**
  — penomoran "N dari M" dihitung dari langkah yang benar-benar tampil.
- Uji statis (`npm run test:guide`, lihat §Hasil implementasi): setiap `target` di `*.guide.ts` harus muncul sebagai `data-guide="…"` di salah satu
  file `.vue` (via `import.meta.glob('/src/**/*.vue', { query: '?raw' })`) — mencegah panduan "yatim" setelah refactor.

### Pemicu

| Pemicu | Perilaku |
|---|---|
| **Login pertama** (belum pernah selesai/lewati tur `shell`) | Setelah antrean pengumuman kosong, tampil tawaran **non-modal** kecil di pojok: "Baru di aplikasi ini? Lihat tur singkat (1 menit)" — [Mulai] [Nanti] [Jangan tampilkan lagi]. Tidak memulai tur otomatis tanpa klik. |
| **Kunjungan pertama ke halaman** yang punya panduan & versi belum dilihat | Tombol "?" di header diberi titik penanda (badge) + tawaran non-modal yang sama sekali per halaman. Mode tawaran bisa dimatikan di menu bantuan. |
| **Tombol "?" di AppHeader** (selalu ada) | Menu: "Tur halaman ini" (nonaktif bila route tidak punya panduan), "Tur pengenalan aplikasi", "Panduan lengkap (MkDocs)" bila URL tersedia, "Atur ulang panduan". |
| **Ikon ⓘ (HelpHint)** | Klik/Enter membuka popover; hover saja tidak cukup (HP tidak punya hover). |

Gate: tawaran/tur **tidak** tampil selama `passkeyOffer`, `pushPrompt.open`, atau antrean pengumuman berisi —
ditambahkan sebagai syarat di `App.vue` mengikuti pola gate yang sudah ada. Tur juga ditutup otomatis bila route berubah.

### Penyimpanan status "sudah dilihat"

**Fase 1 — `localStorage`** (pola `favorites.store.ts`):

```
kunci : isf-guide:{active_tenant_id}:{USERNAME}
nilai : { "v": 1, "seen": { "<guide-id>": { "version": 2, "state": "done" | "dismissed", "at": "2026-12-30" } } }

kunci : isf-guide-offers          ← saklar tawaran otomatis per perangkat ('0' = mati)
```

- Dikunci per user + tenant karena PC cabang sering dipakai bergantian.
- Tur ditawarkan lagi bila `GuideDef.version` > versi tersimpan.
- Kerugian yang diterima: pindah perangkat/browser → tawaran muncul lagi sekali (tidak memblokir, bisa "Nanti").

**Fase 2 (ditunda — keputusan #2)** — sinkron server: tabel `isf_auth.guide_progress(user_id, tenant_id,
guide_id, version, state, updated_at)` + `GET/PUT /api/guide-progress` di BFF (identitas dari session),
mengikuti pola `announcement_read`. Hanya bila kebutuhan lintas perangkat terbukti.

### Perilaku UI & aksesibilitas

- Kartu langkah: judul, isi, "N dari M", [Kembali] [Lanjut]/[Selesai], tombol tutup; gaya token
  (`bg-surface`, `border-border`, `text-muted`), dark mode ikut `theme.store`.
- Sorot: overlay `bg-black/40` dengan "lubang" di sekitar target (box-shadow/clip-path), target tetap tidak
  bisa diklik selama tur (mencegah aksi tak sengaja seperti Ajukan).
- Keyboard: `←/→` navigasi, `Esc` tutup (dicatat `dismissed`), fokus pindah ke kartu, `aria-live="polite"`,
  `role="dialog"` + `aria-labelledby`; hormati `prefers-reduced-motion`.
- HP: kartu tampil sebagai bottom sheet bila lebar < `sm`; langkah `only: 'desktop'` (sidebar) dilewati.
- Tanpa `alert()/confirm()/console.log`; fungsi lokal murni (tanpa API) sehingga aturan #9 (toast async) tidak berlaku
  kecuali fase 2.

### i18n

Tidak diperlukan sekarang: aplikasi monolingual Indonesia tanpa vue-i18n, dan seluruh pengguna operator
lembaga di Indonesia. Model konten memakai `string` biasa; bila kelak ada kebutuhan multi-bahasa, ubah
`title/body` menjadi `Record<'id'|'en', string>` di satu tempat (`types.ts`) — tidak mengunci desain sekarang.

## Halaman percontohan

Dipilih agar mencakup **alur maker → checker** dan tiga pola halaman utama.

| # | Halaman | Route name | Alasan | Fokus panduan |
|---|---|---|---|---|
| P0 | Kerangka aplikasi (shell) | — (`shell`) | Semua user melihatnya; titik masuk user baru | Domain rail, cari menu sidebar, ⭐ Favorit, cabang/tanggal sistem, Ekspor, menu user, tombol "?" |
| P1 | Penghimpunan — Buat | `finance-transactions-fund-collection-create` | Form maker paling sering dipakai; banyak field yang perlu hint (donatur remote, tanggal aktual, item, akun) | Tur form + HelpHint per field + penjelasan "Simpan & Ajukan → masuk Otorisasi" |
| P2 | Otorisasi | `finance-monitoring-authorization` | Checker; konsep status (Menunggu/Diproses/Perlu cek manual) paling sering membingungkan; langkah berbeda per action `edit` | Filter status, centang massal, Otorisasi/Tolak, drawer detail, arti badge |
| ~~P3~~ (di luar pilot, keputusan #3) | Laporan Jurnal Harian | `finance-reports-daily-journal` | Pola "tidak auto-load, klik Tampilkan" sering dikira error | Filter → Tampilkan → Ekspor |

## Urutan implementasi (setelah rancangan disetujui)

| Tahap | Isi | Kriteria selesai |
|---|---|---|
| 0. Spike (½ hari) | Prototipe `GuideTour` dengan `@floating-ui/vue` pada P2 (DataTable PrimeVue + drawer); cek scroll di `<main overflow-y-auto>`, dark mode, HP | Posisi benar saat scroll/resize; keputusan final opsi A vs driver.js |
| 1. Mesin | `types.ts`, `registry.ts`, `visibility.ts`, `guide.store.ts`, `GuideTour.vue`, `HelpHint.vue`, `GuideMenu.vue`, gate di `App.vue`, `@floating-ui/vue` jadi dependensi langsung | Uji unit: filter audience/breakpoint/target hilang, versi & progres localStorage |
| 2. Konten pilot | `shell.guide.ts` + P1 + P2; tambah `data-guide` di view terkait | Uji statis target ↔ `data-guide` lulus; `vue-tsc --noEmit` lulus |
| 3. QA | QA browser manual (Playwright ad-hoc); fixture ui-e2e mematikan tawaran (`isf-guide-offers=0`) agar kartu tawaran tidak menutupi elemen yang diuji | Tur jalan untuk user maker (mis. RAIS) & checker (mis. HADI/ACCALLTEST); browser QA via URL https dev |
| 4. Review | `/nuwis-security` ringan (tanpa v-html, tanpa data sensitif di localStorage) + review UX dengan user/operator | Umpan balik operator dicatat |
| 5. Perluasan | Modul lain bertahap; mirror ke `apps_wakaf/web-vue` (mesin disalin, konten disesuaikan istilah wakaf) | Per modul satu commit `[IN-APP-GUIDE]` |
| 6. (opsional) Fase 2 | Sinkron progres ke server | Hanya bila diputuskan |

Commit tag usulan: `[IN-APP-GUIDE]`. Tidak ada migrasi DB, perubahan BFF, atau seed menu di fase 1
(tur tidak punya menu sendiri; akses mengikuti halaman yang dibuka).

## Keamanan

- Konten statis di bundle, plain text, tanpa `v-html` → tidak ada permukaan XSS baru.
- localStorage hanya menyimpan id panduan, versi, status, tanggal — tanpa data transaksi/PII selain username
  di kunci (sudah tersimpan di sesi browser yang sama).
- Panduan **bukan** kontrol akses: menyembunyikan langkah per role hanya kenyamanan; otorisasi tetap di BFF.

## Batasan & gap

- Progres tidak sinkron antar-perangkat di fase 1.
- Konten tidak bisa diubah admin tanpa deploy (by design fase 1; versi CMS = perluasan terpisah).
- Wakaf menyusul setelah pilot zakat; istilah wakaf perlu konten sendiri.
- Indeks `docs/todos/README.md` belum diperbarui (dibatasi hanya menulis dokumen ini); perbarui saat rancangan disetujui.

## Pertanyaan terbuka (perlu keputusan user) — beserta default bila tidak dijawab

1. **Tur otomatis**: cukup *tawaran* non-modal (user klik Mulai), atau tur shell langsung berjalan pada login pertama?
   Default: tawaran non-modal.
2. **Penulis konten**: siapa yang menulis/menyetujui teks panduan — tim dev dari kode, atau draf dev lalu ditinjau operator/keuangan?
   Default: dev menulis draf dari kode; user meninjau sebelum merge.
3. **Tautan MkDocs**: apakah situs `docs/panduan` di-host (URL)? Default: butir "Panduan lengkap" disembunyikan.
4. **Wakaf**: ikut dibangun bersamaan, atau setelah pilot zakat dinilai? Default: setelah pilot zakat.
5. **Hint ⓘ**: dipasang luas di semua form sejak awal, atau hanya di halaman pilot dulu? Default: halaman pilot dulu.

## Hasil implementasi pilot (2026-12-30, branch `fix/in-app-guide`)

### File

| File | Isi |
|---|---|
| `src/shared/guide/{types,visibility,progress,registry,dom}.ts` | Model konten, filter murni, progres localStorage, registry `import.meta.glob` (eager), pencarian target |
| `src/app/stores/guide.store.ts` | Tur aktif, progres, tawaran, saklar |
| `src/shared/components/guide/GuideLayer.vue` | Kartu tawaran non-modal + `GuideTour`; dipasang di `App.vue` dengan gate `ready` |
| `src/shared/components/guide/GuideTour.vue` | Overlay sorot + kartu langkah (`@floating-ui/vue`); bottom sheet di < `lg` |
| `src/shared/components/guide/HelpHint.vue` | Ikon ⓘ + reka-ui Popover |
| `src/layouts/GuideMenu.vue` | Tombol "?" di `AppHeader` (titik biru = ada panduan halaman yang belum dilihat) |
| `src/app/guides/shell.guide.ts`, `src/modules/finance/guides/*.guide.ts` | Konten P0, P1, P2 (**draf**, perlu ditinjau user) |
| `App.vue`, `AppHeader.vue`, `AppSidebar.vue`, `AppDomainRail.vue`, `AppBottomNav.vue`, `ExportsMenu.vue`, `FundCollectionCreateView.vue`, `AuthorizationView.vue` | Atribut `data-guide`, `<HelpHint>` (4 di P1), gate `loginFlowDone` |
| `tests/guide/guide.test.ts` + script `test:guide` | 10 uji: konten↔`data-guide`, `<HelpHint>`↔hints, id = route, plain text, audience, progres |
| `testing/ui-e2e/lib/fixtures.mjs` | `addInitScript` → `isf-guide-offers=0` |
| `package.json` / lock | `@floating-ui/vue ^1.1.11` jadi dependensi langsung (versi sama dengan yang sudah terpasang; lock hanya +3 baris) |

### Penyimpangan dari rancangan (disengaja)

1. **Uji unit tanpa Vitest**: Vitest ternyata belum terpasang di web-vue. Daripada menambah devDependency
   (perlu `npm ci` ulang di volume `node_modules` container dev), uji ditulis untuk `node:test` dan di-bundle
   dengan esbuild bawaan Vite: `npm run test:guide`. Bisa dipindah ke Vitest bila nanti dipasang.
2. **Saklar tawaran per perangkat** (`isf-guide-offers`), bukan per user di objek progres — supaya ui-e2e
   bisa mematikannya tanpa mengetahui tenant/username.
3. **Tanpa skenario ui-e2e khusus** — sesuai kebiasaan "ui-e2e keep simple"; QA dilakukan manual (di bawah).
4. **Keyboard tur di level window** (capture) selama tur aktif: tur yang dibuka dari menu "?" kehilangan fokus
   karena dropdown mengembalikan fokus ke tombolnya (bug ditemukan saat QA, sudah diperbaiki).

### Verifikasi

- `npm run test:guide`: 10/10 lulus. `vue-tsc --noEmit`: lulus. `vite build`: lulus (konten panduan ikut chunk utama — kecil; ganti ke glob lazy bila konten membesar).
- QA browser (worktree disajikan vite sementara di `127.0.0.1:5199` dengan proxy `/api` → BFF dev, data dev):
  - RAIS (desktop 1440): tawaran tur pengenalan muncul setelah dialog login, 8 langkah, progres tersimpan;
    P1 6 langkah + popover ⓘ "Cabang Produk"; menu "Tur halaman ini" nonaktif di Otorisasi (RAIS tanpa menu tsb).
  - HADI (approver, desktop): tawaran P2, 6 langkah termasuk langkah khusus approver.
  - HADI (HP 390px): tur pengenalan 6 langkah (rail/sidebar dilewati, navigasi bawah tampil), P2 6 langkah sebagai bottom sheet.
  - Tanpa error JS di console (selain 401 cek sesi sebelum login yang memang normal).
- Belum: wakaf, dark mode diperiksa visual, pembaca layar.

## Tahap perluasan: panduan untuk setiap halaman (2026-12-30)

Permintaan user: "buatkan panduan untuk tiap halaman" — 248 route bernama ber-komponen (di luar `login`/`no-tenant`).
Cek cakupan: `npm run guide:coverage [-- <prefix-route>]`.

### Perubahan mesin sebelum perluasan
- `GuideDef.routes?: string[]` — satu panduan untuk beberapa route yang memakai view sama (mis. `...-create` + `...-edit`).
- Katalog dimuat **lazy** (`shared/guide/catalog.ts` diimpor dinamis oleh `registry.ts`, dipicu GuideLayer) → konten ±250 panduan tidak masuk bundle awal.
- `tests/guide/guide.test.ts` menemukan semua `*.guide.ts` otomatis dan memeriksa: nama file = id, id/alias = route yang ada,
  satu route satu panduan, `menu_key` terdaftar, target ↔ `data-guide`, `<HelpHint>` ↔ hints, plain text, 1–10 langkah, body ≤ 500 karakter.

### Aturan menulis konten (wajib untuk setiap worker)
1. **Satu file per halaman**: `src/modules/<modul>/guides/<nama-route>.guide.ts` (`src/app/guides/` untuk route di `src/router/index.ts`),
   `export default { ... } satisfies GuideDef`, hanya `import type`. Route create/edit/detail yang memakai view yang sama → satu file + `routes: [...]`.
2. **Akurat dari kode**: baca view + komponen anaknya + label di template. Jangan menebak aturan bisnis; bila tidak yakin, jelaskan
   apa yang terlihat di layar saja. Pakai istilah persis seperti label tombol/kolom.
3. **Bahasa Indonesia, plain text, ringkas**: 3–7 langkah; langkah 1 tanpa `target` = tujuan halaman (1–2 kalimat). Body ≤ 3 kalimat.
4. **Target**: tambahkan `data-guide="<prefix>.<nama>"` (English kebab, prefix = nama halaman singkat, mis. `donor-list.search`)
   pada elemen yang **selalu tampil** (toolbar, filter, tombol Tambah/Tampilkan/Ekspor, header tabel, section form). Untuk baris
   tabel dinamis: `:data-guide="idx === 0 ? '...' : undefined"`. Komponen bersama di `shared/components/` **tidak** diubah —
   pasang atribut di pembungkus/elemen milik view.
5. **Pola halaman**: list (cari/filter → paginasi di atas → aksi baris → Tambah), form (section wajib → isian khusus → Simpan/Submit
   + apa yang terjadi setelahnya, mis. masuk Otorisasi), laporan (filter → Tampilkan; data tidak dimuat otomatis → Ekspor),
   dashboard (arti tiap kartu/widget utama + filter periode/cabang).
6. **Role**: langkah untuk tombol yang di-`v-if` per hak akses diberi `audience: { actions: [...] }` sesuai `usePermission`/`menuActions`
   yang dipakai view tersebut. `menu_key` = `meta.menu_key` route.
7. **HelpHint ⓘ** hanya untuk isian yang benar-benar membingungkan (maks. ±3 per form), `<HelpHint guide="<id>" hint="<key>" />` di dalam label.
8. Jangan mengubah logika, style, atau perilaku halaman selain menambah atribut `data-guide` dan `<HelpHint>`.

