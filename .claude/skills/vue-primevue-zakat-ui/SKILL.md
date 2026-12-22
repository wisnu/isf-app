---
name: vue-primevue-zakat-ui
description: >
  Use this skill when building or generating Vue 3 UI components, pages, or
  layouts for the isf-app ZISWAF platform (Zakat + Wakaf portals) using
  PrimeVue 4 unstyled + Tailwind CSS v4 + reka-ui hybrid stack. Triggers
  whenever the user asks to: create a table, form, dialog, page, dashboard,
  or any UI component; scaffold a new page or route; add pagination (ALWAYS
  top-placed using standalone Paginator, never DataTable built-in); build
  filters, status badges, approval workflows, report pages, or role-gated UI.
  Also triggers on requests like "add a list page", "create the muzakki table",
  "build the distribution form", "scaffold the admin layout", "add a laporan
  page", or any frontend task in the web-vue service. When in doubt, use this
  skill — it encodes all project-specific conventions that override generic
  Vue or PrimeVue defaults.
---

# isf-app web-vue — UI Skill
# Stack: Vue 3.5 + PrimeVue 4.5 (unstyled) + Tailwind CSS v4 + reka-ui

This skill encodes all UI conventions, stack rules, and code patterns for the
isf-app ZISWAF platform frontend (web-vue service). Always consult this before
generating any Vue component, page, or layout in this project.

---

## Stack Quick Reference

- **Vue 3.5** — `<script setup lang="ts">` + Composition API. No Options API. No `.js` files in `src/`.
- **PrimeVue 4.5** — **unstyled mode**. Zero default styles. Used for headless complex components only.
- **reka-ui** — shadcn-vue pattern. Used for primitives alongside `shared/components/`.
- **Tailwind CSS v4** — ALL visual styling. Layout, spacing, colors, responsive.
- **Pinia 2.2** — All shared state. No Vuex.
- **Vue Router 4.4** — Named routes only. Every protected route has `meta.menu_key`.
- **Lucide icons** — Only icon library. No PrimeIcons, no Heroicons.
- **`shared/api/client.ts`** — Only HTTP layer. No Axios, no raw `fetch()`.

> ⚠️ CRITICAL: PrimeVue is UNSTYLED. Never assume or generate PrimeVue default
> theme classes. All visual appearance comes from Tailwind utilities.

---

## #1 Rule — Stack Boundaries

| What | Tool |
|---|---|
| Headless complex components (DataTable, Dialog, Steps, Paginator) | PrimeVue (unstyled) |
| Primitives (Button, Input, Card, Alert, Badge, Modal) | `shared/components/` + reka-ui |
| All visual styling, layout, spacing, colors | Tailwind CSS |
| Charts | Chart.js via vue-chartjs |
| Icons | Lucide icons only |
| HTTP calls | `shared/api/client.ts` — GET/POST/blob |

Never install new UI libraries. Use what exists in `shared/components/` first.

---

## #2 Rule — Pagination ALWAYS on Top

> NEVER use DataTable's `:paginator="true"` built-in prop.
> ALWAYS use a standalone `<Paginator>` placed ABOVE the `<DataTable>`.

```vue
<!-- TOP PAGINATION — always this pattern -->
<div class="flex items-center justify-between px-4 py-2 bg-surface border-x border-border">
  <span class="text-sm text-surface-400">
    Showing {{ from }}–{{ to }} of <strong>{{ total }}</strong> records
  </span>
  <Paginator
    v-model:first="first"
    :rows="rows"
    :total-records="total"
    :rows-per-page-options="[10, 25, 50, 100]"
    template="RowsPerPageDropdown FirstPageLink PrevPageLink PageLinks NextPageLink LastPageLink"
    class="!p-0 !bg-transparent"
    @page="onPage"
  />
</div>
<DataTable :value="records" lazy :loading="loading" ...>
  ...
</DataTable>
```

Default rows per page: **25**. Always lazy mode — all data is server-side.

> ⚠️ `v-model:first` requires a **writable ref or writable computed** — never an inline expression like `(page - 1) * pageSize`. That causes a Vite compile error: *"v-model value must be a valid JavaScript member expression"*.

```ts
// correct — writable computed bridges page ↔ first offset
const first = computed({
  get: () => (page.value - 1) * pageSize.value,
  set: (val: number) => { page.value = Math.floor(val / pageSize.value) + 1 },
})
// then in template: v-model:first="first"

// wrong — inline expression not writable
// v-model:first="(page - 1) * pageSize"   ← compile error
```

---

## #3 Rule — Table 3-Part Layout

Every list page MUST follow this structure:

```
┌─────────────────────────────────────────────┐
│ TOOLBAR: [Search] [Filter]   [Export] [Add] │  ← rounded-t, border-t, border-x
├─────────────────────────────────────────────┤
│ PAGINATION: Showing 1–25 of 342   [< 1 2 >] │  ← border-x
├─────────────────────────────────────────────┤
│ TABLE HEADERS                               │
│ row 1                                       │  ← border, rounded-b
│ row 2 ...                                   │
└─────────────────────────────────────────────┘
```

---

## #4 Rule — Date Handling

- **Display in template:** always `dmy(isoString)` from `shared/utils/date.ts` → `DD-MM-YYYY` (or `dmyShort()` for short header format `DD Mmm YYYY`)
- **API payload / v-model:** always ISO `YYYY-MM-DD`
- **User date input:** always `<DateField v-model="..." />` from `shared/components/DateField.vue`
- Never format dates inline — never use `new Date().toLocaleDateString()` in templates

```vue
<!-- correct -->
<span>{{ dmy(row.tanggal) }}</span>
<DateField v-model="form.tanggal" />

<!-- wrong -->
<span>{{ new Date(row.tanggal).toLocaleDateString() }}</span>
<input type="date" v-model="form.tanggal" />
```

---

## #5 Rule — Use Existing UI Components

Before building anything new, check `shared/components/` for:

| Need | Component |
|---|---|
| Any date input | `DateField.vue` |
| Currency / amount input (with thousand separator) | `AmountInput.vue` — `v-model` = `number \| null`, displays `1.500.000` format |
| Long dropdown / combobox | `SearchSelect.vue` (keyboard nav + clear) |
| Short dropdown (≤ ±15 opsi: status, bulan, valuta) | `Select.vue` — slot `<option>`, `v-model` boleh number/null |
| Text input | `Input.vue` — `v-model` menerima `string \| number \| null` (+ `.number`/`.trim`) |

> Semua kontrol form setinggi **h-9** (`Input`, `Select`, `SearchSelect`, `DateField`, `AmountInput`) agar sejajar dalam satu baris.
| Pagination display | `TablePagination.vue` |
| Modal / dialog | `Modal.vue` — dua pola: (a) `<Modal v-if="show" @close=…>` + slot `#header`; (b) `<Modal v-model:open="show" title="…" size="sm\|md\|lg\|xl\|2xl\|3xl">`. Slot `#footer` opsional; body scroll otomatis (max 90vh) |
| Button, Card, Input, Alert | `shared/components/` primitives |

Only create a new `shared/components/` file if nothing fits.

---

## #6 Rule — Report Pages: No Auto-Load

Report / laporan pages MUST NOT fetch data on component mount.

```vue
<!-- correct — fetch only on button click -->
<template>
  <div>
    <!-- filter form -->
    <button @click="fetchReport">Tampilkan</button>
    <!-- show empty state until fetched -->
    <EmptyState v-if="!data.length && !loading" message="Pilih filter lalu klik Tampilkan" />
    <DataTable v-else :value="data" ... />
  </div>
</template>

<script setup lang="ts">
const data = ref([])
const loading = ref(false)

async function fetchReport() {
  loading.value = true
  try {
    const res = await GET('/api/finance/report/...')
    data.value = res.data
  } finally {
    loading.value = false
  }
}
// NO onMounted() fetch here
</script>
```

---

## #7 Rule — Menu Keys

- All menu keys live in `shared/constants/menu-keys.ts` (`MENU_KEYS` const tuple + `MenuKey` type)
- Every protected route must have `meta.menu_key` (validated directly by `vue-tsc` via `src/types/router.d.ts` — do NOT use `as MenuKey`)
- Never hardcode menu key strings outside valid `MENU_KEYS`

```ts
// shared/constants/menu-keys.ts
export const MENU_KEYS = [
  'dashboard.overview',
  'finance.coa',
  'finance.reports.daily_cash',
  // add new keys here
] as const

// modules/finance/routes.ts
{ path: '/finance/master/coa', name: 'finance-coa', component: CoaView, meta: { title: 'COA', menu_key: 'finance.coa', domain: 'finance' } }
```

---

## #8 Rule — API Calls

Use `shared/api/client.ts` exclusively:

```ts
import { GET, POST, blob } from '@/shared/api/client'

// fetch list
const res = await GET('/api/finance/master/coa', { page: 1, limit: 25 })
// res.data → array, res.pagination → { page, limit, total, total_pages }

// mutation
const res = await POST('/api/finance/master/coa', payload)

// download xlsx
const file = await blob('/api/finance/report/daily-cash/export.xlsx', params)
```

Handle API response shape:
```ts
// success list: { data: [], pagination: { page, limit, total, total_pages }, meta }
// success single: { data: {}, meta }
// error: { error: { code, message, details }, meta }
```

Handle these error codes in UI:
- `UNAUTHORIZED` (401) → redirect to `/login`
- `MENU_DENIED` (403) → show access denied message
- `BRANCH_DENIED` (403) → show branch restriction message
- `VALIDATION_ERROR` (422) → show field-level validation errors

---

## #9 Rule — Async Feedback

Every async operation MUST have all three states:

```ts
const loading = ref(false)

async function save() {
  loading.value = true
  try {
    await POST('/api/...', form.value)
    toast.success('Berhasil disimpan')
  } catch (e) {
    toast.error('Gagal menyimpan data')
  } finally {
    loading.value = false
  }
}
```

Never use `alert()`, `confirm()`, or `console.log` in components.

---

## #10 Rule — Role-Based UI

```ts
const auth = useAuthStore()
// auth.hasMenu(key)  — preferred: returns boolean, key dari registry.ts
// auth.menus[]       — raw array menu key strings
// auth.roles[]       — role codes
// auth.branch_access — 'all' | 'single'

// Gunakan auth.hasMenu() — lebih eksplisit dari auth.menus.includes()
const canOtorisasi = computed(() => auth.hasMenu('keuangan.monitoring.otorisasi'))
```

```vue
<!-- v-if ONLY — jangan pernah CSS display:none -->
<Button v-if="auth.hasMenu('keuangan.monitoring.otorisasi')" label="Otorisasi" />
<Button v-if="auth.roles.includes('admin')" label="Hapus" />
```

### Sidebar: item HARUS punya menu_key — disembunyikan jika tidak ada akses

Setiap item di `AppSidebar.vue` wajib punya `menu_key`. Item tanpa `menu_key` selalu muncul.

```typescript
// MenuItem interface di AppSidebar.vue
{ label: 'Otorisasi', to: '/keuangan/monitoring/otorisasi', icon: ShieldCheck, menu_key: 'keuangan.monitoring.otorisasi' }
```

Sidebar menggunakan `visibleChildren()` untuk filter item berdasarkan `auth.hasMenu()`:
- Item dengan `menu_key` yang tidak ada di `auth.menus[]` → **disembunyikan**
- Section heading (Monitoring, Transaksi, dll) → **disembunyikan otomatis** jika tidak ada item visible di bawahnya
- Parent item (Keuangan, Laporan) → **disembunyikan** jika semua children tersembunyi

Saat menambah menu baru: daftarkan `menu_key` di `shared/constants/menu-keys.ts` terlebih dahulu.

---

## #11 Rule — RTL Support

```vue
<!-- pair all directional classes -->
<div class="text-left rtl:text-right ml-4 rtl:ml-0 rtl:mr-4 pl-3 rtl:pl-0 rtl:pr-3">
```

---

## #12 Rule — Layout Width: Maximize for 1080p, Mobile Friendly

**Primary target:** desktop 1920×1080 (office workstation). **Secondary target:** mobile (branch staff smartphones).

### Core Principle

Content must **fill the full width** of the working area. With a ~256px sidebar, the effective content area on 1080p is ~1660px — use it. Do not shrink pages with narrow `max-w-*` wrappers.

```vue
<!-- correct — fills the content area -->
<div class="p-4 sm:p-6 space-y-4">...</div>

<!-- wrong — unnecessarily constrains content -->
<div class="max-w-4xl mx-auto p-6">...</div>
```

Exception: dialogs and modals may use a bounded width (`max-w-xl`, `max-w-2xl`, etc.).

### Page Wrapper

Every page component should open with a full-width wrapper and responsive padding:

```vue
<template>
  <div class="p-4 sm:p-6 space-y-4">
    <!-- content here -->
  </div>
</template>
```

### Responsive Grid

Collapse to 1 column on mobile, expand on larger screens:

```vue
<!-- Dashboard summary cards / KPI widgets -->
<div class="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">...</div>

<!-- Two-column form layout -->
<div class="grid grid-cols-1 md:grid-cols-2 gap-4">...</div>

<!-- Filter bar (laporan) -->
<div class="flex flex-wrap gap-3 items-end">...</div>
```

### Tables — Full Width + Horizontal Scroll on Mobile

DataTable must be `w-full`. Wrap with `overflow-x-auto` so mobile users can scroll horizontally:

```vue
<div class="overflow-x-auto rounded-b border border-surface-200">
  <DataTable :value="records" class="w-full" ...>
    <Column field="..." header="..." class="min-w-[120px]" />
  </DataTable>
</div>
```

Use `min-w-[Xpx]` on columns as a floor — never fixed pixel widths that block growth.

### Sidebar Pivot Breakpoint

- **`lg:` and above** — sidebar visible, content offset right
- **Below `lg:`** — sidebar hidden, shown as drawer overlay on toggle

Use `lg:` as the single pivot between mobile and desktop layout variants.

### Breakpoint Reference (Tailwind v4)

| Prefix | Min-width | Context |
|---|---|---|
| *(none)* | 0px | Mobile base |
| `sm:` | 640px | Tablet portrait |
| `md:` | 768px | Tablet landscape |
| `lg:` | 1024px | Small desktop / laptop — sidebar pivot |
| `xl:` | 1280px | 1080p desktop — primary target |
| `2xl:` | 1536px | Wide monitor |

---

## CSS Layer Order (main.css — do not change)

```css
@layer tailwind-base, primevue, tailwind-utilities;
@import "tailwindcss/base"       layer(tailwind-base);
@import "tailwindcss/components";
@import "tailwindcss/utilities"  layer(tailwind-utilities);
```

---

## File & Naming Conventions

| Type | Pattern | Example |
|---|---|---|
| Pages / Views | `[Feature]View.vue` | `CoaView.vue` |
| List views | `[Feature]ListView.vue` | `MuzakkiListView.vue` |
| Laporan views | `Laporan[Name]View.vue` | `LaporanKasView.vue` |
| Reusable UI | `shared/components/[Name].vue` | `SearchSelect.vue` |
| Widget (chart) | `modules/{domain}/components/widgets/[Name]Widget.vue` | `PenghimpunanWidget.vue` |
| Composables | `shared/composables/use[Name].ts` | `useFetch.ts` |
| Stores | `app/stores/[feature].store.ts` | `app/stores/auth.store.ts` |

> **Konvensi sufiks**: Semua file halaman menggunakan suffix **`View.vue`** (bukan `Page.vue`).
> Contoh: `RegularProgramView.vue`, `ProposalListView.vue`, `MustahiqCorporateView.vue`.

All files use **TypeScript** (`.ts`, `<script setup lang="ts">`).

---

## Key PrimeVue Headless Components

| Feature | PrimeVue Component |
|---|---|
| Report/laporan data listing (with sorting) | DataTable, Column |
| Multi-step workflow | Steps / Stepper |
| Overlays | Dialog, OverlayPanel |
| Confirmations | ConfirmDialog + useConfirm() |
| File upload | FileUpload |

> ⚠️ **DataTable untuk laporan saja.** Transaction list pages (Penyaluran, Penghimpunan, Otorisasi) menggunakan **native `<table>`** — bukan PrimeVue DataTable.

All other UI (buttons, inputs, cards) → use `shared/components/` instead of PrimeVue.

---

## #13 Rule — Transaction List Page Pattern (Standar Wajib)

> Referensi implementasi: `PenyaluranDanaView.vue`. Semua list view transaksi keuangan wajib mengikuti pola ini.

### Struktur

```
space-y-0                          ← tidak ada gap antar bagian (border menyambung)
  <PageHeader title subtitle>      ← SATU-SATUNYA judul halaman (H1) + aksi di slot #actions.
                                     Topbar zakat hanya breadcrumb 1 baris — jangan buat judul kedua.
  <Alert v-if="errorMsg">

  <!-- Toolbar (filter card) -->
  rounded-t border bg-surface px-4 py-3

  <!-- Count + pagination bar -->
  border-x bg-surface px-4 py-2
    text-xs text-muted              ← "Showing X–Y of Z records" atau "Tidak ada data"
    + "(+ N draft/pending)" in yellow
    TablePagination (bukan PrimeVue Paginator)

  <!-- Table -->
  overflow-x-auto rounded-b border
    <table class="data-table">               ← standar global di styles.css (12px sel, 11px header UPPERCASE)
      <thead> <th>…</th> <th class="text-right">…</th> <th class="text-right col-actions">Aksi</th>
      <tbody>
        submission rows: bg-amber-50/40 dark:bg-amber-500/10   (warna khusus saja)
        transaction rows: cursor-pointer                        (border & hover dari .data-table)
    ⚠️ JANGAN tulis padding/font/hover/border di th/td/tr — sudah diatur `.data-table`.
       Boleh: text-right/center, w-*/min-w-*, pl-* (indent), font-mono, warna teks/badge.
       Sel tidak wrap (1 baris); teks bebas panjang (keterangan/alamat) → <td class="cell-text">.
       Kolom Aksi terakhir → th.col-actions (sticky kanan). Laporan/drawer → `data-table data-table-compact`.
    📱 Halaman DAFTAR (list/CRUD/inquiry) → `<table v-stack-mobile class="data-table">`: di bawah lg tiap baris
       jadi kartu berlabel (label dari teks <th>; kolom th.col-actions jadi baris tombol). Thead harus 1 baris.
       JANGAN untuk laporan keuangan (perlu banding per kolom) atau tabel berisi input — tetap geser horizontal.
       Cek: `node testing/ui-e2e/tools/mobile-audit.mjs --only <prefix>` → 0 route bermasalah.
```

### State wajib

```typescript
const page = shallowRef(1)          // 1-based
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const hasLoaded = shallowRef(false)  // false sampai load() pertama selesai
const actionLoading = shallowRef<number | null>(null)  // ID submission yg sedang diproses

function goto(target: number) {
  page.value = Math.min(Math.max(1, target), totalPages.value || 1)
  load()
}
```

### Toolbar standar (transaksi dengan filter tanggal)

```vue
<div class="flex flex-wrap items-end gap-3 rounded-t border bg-surface px-4 py-3">
  <div class="flex items-end gap-2">
    <div>
      <label class="mb-1 block text-xs font-medium text-muted">Dari</label>
      <DateField v-model="begin" />
    </div>
    <div>
      <label class="mb-1 block text-xs font-medium text-muted">Sampai</label>
      <DateField v-model="end" />
    </div>
  </div>
  <div>
    <label class="mb-1 block text-xs font-medium text-muted">No. Transaksi</label>
    <input v-model="search" placeholder="Cari no. transaksi..."
           class="h-9 rounded border px-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary bg-surface border-border-strong"
           @keyup.enter="() => { page = 1; load() }" />
  </div>
  <!-- Tampilkan button: PRIMARY (green), bukan secondary/gray -->
  <Button size="sm" class="gap-1.5 h-8 text-xs" :disabled="loading" @click="() => { page = 1; load() }">
    <Search class="w-3.5 h-3.5" />
    {{ loading ? 'Memuat...' : 'Tampilkan' }}
  </Button>
</div>
```

### Count bar standar

```vue
<div class="flex items-center justify-between border-x bg-surface px-4 py-2">
  <span class="text-xs text-muted">
    {{ hasLoaded ? showCount : 'Pilih tanggal dan klik Tampilkan' }}
    <span v-if="subRows.length" class="ml-2 text-yellow-600">(+ {{ subRows.length }} draft/pending)</span>
  </span>
  <TablePagination
    v-if="hasLoaded && totalPages > 1"
    :page="page" :total-pages="totalPages" :total="total" :page-size="pageSize"
    @goto="goto"
  />
</div>
```

### Table header standar

```vue
<thead>
  <tr>
    <th>No. Transaksi / Draft</th>
    <th>Tanggal</th>
    <!-- kolom per fitur -->
    <th class="text-right">Jumlah</th>
    <th class="text-center">Status</th>
    <th class="col-actions">Aksi</th>
  </tr>
</thead>
```

### Submission row standar (amber tint, draft label)

```vue
<tr class="bg-amber-50/40 dark:bg-amber-900/10">
  <td class="font-mono text-subtle">Draft #{{ row.id }}</td>
  <!-- ... -->
  <td class="text-center"><StatusBadge :status="row.status" /></td>
  <td>
    <!-- DRAFT: Submit + Edit -->
    <template v-if="row.status === 'DRAFT'">
      <button class="rounded border border-primary px-2 py-0.5 text-xs font-medium text-primary hover:bg-primary hover:text-white transition disabled:opacity-50"
              :disabled="actionLoading === row.id" @click="submitDraft(row.id)">Submit</button>
      <button class="rounded border border-border-strong px-2 py-0.5 text-xs font-medium text-secondary hover:bg-surface-muted transition disabled:opacity-50"
              :disabled="actionLoading === row.id" @click="editDraft(row.id)">Edit</button>
    </template>
    <!-- PENDING: read-only -->
    <template v-else-if="row.status === 'PENDING'">
      <span class="text-xs text-muted">Menunggu otorisasi</span>
    </template>
    <!-- REJECTED: Revisi + Hapus + tooltip -->
    <template v-else-if="row.status === 'REJECTED'">
      <button class="rounded border border-amber-500 px-2 py-0.5 text-xs font-medium text-amber-600 hover:bg-amber-50 transition disabled:opacity-50"
              :disabled="actionLoading === row.id" @click="editDraft(row.id)">Revisi</button>
      <button class="rounded border border-red-400 px-2 py-0.5 text-xs font-medium text-red-500 hover:bg-red-50 transition disabled:opacity-50"
              :disabled="actionLoading === row.id" @click="deleteDraft(row.id)">Hapus</button>
      <span v-if="row.rejection_notes" :title="row.rejection_notes"
            class="cursor-help text-xs text-red-400 underline decoration-dotted">Alasan</span>
    </template>
  </td>
</tr>
```

### Transaction row standar (hover, clickable ke detail)

```vue
<tr class="cursor-pointer" @click="openDetail(row)">
  <td class="font-mono text-xs">{{ row.transaction_no ?? '-' }}</td>
  <!-- ... -->
</tr>
```

### Empty states

```vue
<tr v-if="!hasLoaded">
  <td :colspan="8" class="py-8 text-center text-subtle">
    Pilih tanggal dan klik Tampilkan untuk melihat data.
  </td>
</tr>
<tr v-else-if="mergedRows.length === 0">
  <td :colspan="8" class="px-4 py-8 text-center text-subtle">
    Tidak ada transaksi dalam periode ini.
  </td>
</tr>
```

---

## Brand Color Tokens

CSS variables di `src/styles.css` (berlaku untuk kedua portal):

```css
--color-primary:    #1B4F72;  /* deep navy — AppHeader, sidebar, default buttons */
--color-positive:   #16a34a;  /* green — success/save actions (success variant) */
--color-warning:    #d97706;  /* amber — pending status */
--color-destructive:#b91c1c;  /* red — delete/error */
--color-accent:     #0f766e;  /* teal — accent highlights */
```

> ⚠️ **Jangan ubah `--color-primary` ke hijau** — AppHeader dan sidebar menggunakan
> `bg-primary`, sehingga primary harus selalu navy `#1B4F72`. Hijau hanya untuk
> tombol `success` (save/submit), bukan primary.

---

## #14 Rule — Theme Tokens, Dark Mode & Typography (WAJIB)

Sumber: `src/styles.css`. Dark mode **didukung penuh** — token otomatis berganti nilai di `.dark`,
jadi pakai token dan **jangan** menulis pasangan `dark:` untuk warna netral.

| Kebutuhan | Kelas | ≈ lama |
|---|---|---|
| Teks utama | `text-foreground` | zinc/slate-700…900 |
| Teks sekunder | `text-secondary` | zinc/slate-600 |
| Label, keterangan, count bar | `text-muted` | zinc/slate-500 |
| Placeholder, ikon redup, empty state | `text-subtle` | zinc/slate-300…400 |
| Latar halaman | `bg-background` | — |
| Kartu, tabel, toolbar, input | `bg-surface` | `bg-white` |
| Header tabel, hover baris, disabled | `bg-surface-muted` | zinc/slate-50…100 |
| Garis default (juga `border` tanpa warna) | `border-border` | zinc/slate-100…200 |
| Border input / kontrol | `border-border-strong` | zinc/slate-300…400 |

- ❌ **Jangan** pakai `zinc-*` / `slate-*` / `gray-*` / `neutral-*` / `stone-*` / `bg-white` untuk warna netral.
  Pengecualian: elemen yang **selalu gelap** (pita judul form `bg-slate-800`, domain rail) — beri class `dark`
  pada kontainernya agar token di dalamnya memakai nilai gelap.
- **Tint warna** (badge, alert, item aktif) wajib berpasangan dengan dark:
  `bg-blue-50 dark:bg-blue-500/15 text-blue-700 dark:text-blue-300 border-blue-200 dark:border-blue-500/30`.
- **Chart**: jangan hardcode hex — pakai `useChartTheme()` (`shared/composables/useChartTheme.ts`), palet `--color-chart-1..8`.
- **Tipografi**: font Inter (self-host). Skala teks data: sel tabel `text-xs` (12px), header tabel / badge / caption
  `text-2xs` (11px). ❌ **Jangan** `text-[Npx]` — minimum 11px.
- **Judul halaman**: `<h1 class="text-2xl font-bold tracking-tight">` (atau `PageHeader.vue`).
- **Padding halaman** sudah diberikan `App.vue` (`<main>`); wrapper view cukup `space-y-4`. Tanpa `max-w-*` di wrapper halaman.
- **Inline `style`** dilarang — `<Column class="min-w-[9rem] text-right">`, bukan `style="min-width:9rem"`.
- **Alias shadcn** (`text-muted-foreground`, `bg-muted`, `ring-ring`, `border-input`) terdefinisi sebagai alias agar kode lama
  tampil benar (`bg-muted` = `bg-surface-muted`, bukan warna teks). Kode baru: pakai token kanonik di tabel atas.

Cek otomatis (jalankan dari `apps_zakat/web-vue`, harus `cek: 0 file`):
```bash
node scripts/codemod-visual-tokens.mjs --check   # tanpa --check = perbaiki otomatis
```

---

## Button Variants — Standar Wajib

```vue
<!-- Default — dark navy fill. Untuk action utama halaman (Tampilkan, Cari, Tambah) -->
<Button>Tampilkan</Button>
<Button variant="default" size="sm">+ Input Transaksi</Button>

<!-- Success — green outline. WAJIB untuk save/submit/simpan -->
<Button variant="success" @click="save">Simpan Transaksi</Button>
<Button variant="success" @click="submit">Submit untuk Otorisasi</Button>

<!-- Outline — gray border. Untuk Batal / Tutup / Reset -->
<Button variant="outline" @click="close">Tutup</Button>
<Button variant="outline" @click="reset">Reset</Button>

<!-- Destructive — red fill. Untuk Delete (selalu dalam modal konfirmasi) -->
<Button variant="destructive" @click="confirmDelete">Hapus</Button>

<!-- Ghost — no bg. Untuk navigasi ringan / back links -->
<Button variant="ghost">Kembali</Button>
```

### Kapan memakai variant mana

| Aksi | Variant |
|---|---|
| Simpan / Submit / Konfirmasi | `success` |
| Cari / Tampilkan / Filter / Tambah | `default` |
| Batal / Tutup / Reset | `outline` |
| Hapus / Void (dalam confirm modal) | `destructive` |
| Link navigasi / back | `ghost` |

---

## Adding a New Laporan Page (Frontend Steps Only)

1. Create `src/modules/finance/views/reports/Report[Name]View.vue`
   - Filter form at top
   - "Tampilkan" button to trigger fetch (no auto-load on mount)
   - DataTable with top Paginator
   - Export xlsx button → calls `blob('/api/finance/report/[name]/export.xlsx', params)`
2. Add menu key to `src/shared/constants/menu-keys.ts`
3. Add route to `src/modules/{domain}/routes.ts` with `meta.menu_key`
4. Add sidebar entry under "Laporan" group in `src/modules/{domain}/menu.ts`
