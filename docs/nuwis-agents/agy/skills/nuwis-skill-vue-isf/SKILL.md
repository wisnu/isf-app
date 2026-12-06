---
name: nuwis-skill-vue-isf
description: >-
  Konvensi Vue 3 spesifik isf-app (pagination di atas, DateField, dmy()/dmyShort(), shared/api/client.ts, menu_key, theme tokens/dark mode, naming English, PrimeVue unstyled, Tailwind 4, Lucide). Gunakan sebelum menulis/mengubah halaman atau komponen Vue di apps_*/web-vue. Override panduan Vue generik.
---

# Skill: nuwis-skill-vue-isf
## Konvensi Vue 3 Spesifik isf-app

Skill ini mencakup konvensi proyek yang **override** semua panduan Vue generik.
Sumber kebenaran akhir adalah CLAUDE.md project. Gunakan skill ini sebagai
quick reference saat menulis halaman untuk isf-app.

---

## Naming Convention — Bahasa Inggris (WAJIB)

Folder, route, path API, dan field data semua **English**. Bahasa Indonesia HANYA
untuk teks tampilan (label, judul, toast, pesan).

- **Path API** (string di `GET/POST/blob`): English kebab-case → `/api/fund-collection`, `/api/cash-advance`, `/api/report/balance-sheet`. JANGAN `/api/penghimpunan`, `/api/keuangan/...`.
- **Field JSON** yang dibaca/dikirim (interface TS, binding template): English snake_case → `account_no`, `transaction_date`, `opening_balance`. JANGAN `rekening`, `tanggal`, `saldo_awal`.
- **Query param**: `date`, `month`, `year` — JANGAN `tanggal`, `bulan`, `tahun`.
- **Folder/file view**: `modules/finance/views/transaction/fund-collection/FundCollectionListView.vue` (English, suffix `View` bukan `Page`).
- **BEKU**: nilai literal `entity_type` di payload (`entity_type: 'penghimpunan'`) — jangan ubah.
- **Bahasa Indonesia BOLEH** di: judul/label UI, `toast.success('... untuk otorisasi')`, teks `<template>`, komentar.

> Glossary: `docs/todos/2026-06-20-002-refactor-naming-english/glossary.md`

---

## Stack yang Digunakan

| Layer | Tool | Catatan |
|---|---|---|
| Framework | Vue 3.5 + TypeScript | Selalu `<script setup lang="ts">` |
| Components | PrimeVue 4 **unstyled** | Tidak ada default PrimeVue styles |
| Primitives | reka-ui + `shared/components/` | Buttons, inputs, alerts, badges |
| Styling | Tailwind CSS 4.0 | Layout + semua visual styling |
| Icons | `lucide-vue-next` | BUKAN PrimeIcons |
| HTTP | `shared/api/client.ts` | BUKAN fetch/axios langsung |
| Date | `shared/utils/date.ts` `dmy()` | BUKAN Intl/dayjs inline |
| State | Pinia 2.2 | Tidak perlu store global — gunakan `ref` lokal jika cukup |

---

## Rule 1: Pagination Selalu di Atas — Dalam Satu Card

Toolbar, pagination, dan tabel **wajib dibungkus dalam satu card bersambung**
(`rounded-xl border overflow-hidden`). Tidak boleh berdiri sendiri.

```vue
<!-- BENAR — satu card container: -->
<div class="rounded-xl border border-border bg-surface overflow-hidden">

  <!-- Toolbar: search + action buttons -->
  <div class="px-4 py-2.5 border-b border-border flex items-center justify-between gap-3">
    <div class="relative flex-1 max-w-xs">
      <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
      <input
        v-model="searchInput"
        placeholder="Cari..."
        class="h-8 w-full rounded pl-8 pr-3 text-xs border border-border bg-background
               focus:outline-none focus:ring-1 focus:ring-ring"
      />
    </div>
    <Button v-if="auth.hasMenu(MENU_KEYS.TAMBAH_KEY)" size="sm" @click="openAdd">
      <Plus class="w-3.5 h-3.5 mr-1" /> Tambah
    </Button>
  </div>

  <!-- Pagination: SELALU di atas tabel, bukan di bawah -->
  <div class="px-4 py-2 border-b border-border flex items-center justify-between">
    <span class="text-xs text-muted tabular-nums">
      <template v-if="loading">Memuat...</template>
      <template v-else-if="totalRec > 0">
        {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} data
      </template>
      <template v-else>Tidak ada data</template>
    </span>
    <TablePagination
      :page="page"
      :total-pages="totalPages"
      :total="totalRec"
      :page-size="pageSize"
      @prev="page > 1 && (page--, loadData())"
      @next="page < totalPages && (page++, loadData())"
      @update:page-size="(s) => { pageSize = s; page = 1; loadData() }"
    />
  </div>

  <!-- Tabel: TIDAK pakai :paginator="true" -->
  <div class="overflow-x-auto">
    <table class="w-full text-sm">
      <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
        <tr>
          <th class="px-4 py-2 text-left font-medium">Kolom 1</th>
          <th class="px-4 py-2 text-left font-medium">Kolom 2</th>
          <th class="px-4 py-2 text-right font-medium w-24">Aksi</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-border">
        <tr v-if="loading">
          <td colspan="3" class="px-4 py-8 text-center text-muted-foreground text-xs">Memuat...</td>
        </tr>
        <tr v-else-if="!rows.length">
          <td colspan="3" class="px-4 py-8 text-center text-muted-foreground text-xs italic">
            Tidak ada data yang ditemukan.
          </td>
        </tr>
        <tr v-for="row in rows" :key="row.id" class="hover:bg-muted/30 transition-colors">
          <td class="px-4 py-1 text-xs">{{ row.kolom1 }}</td>
          <td class="px-4 py-1 text-xs">{{ row.kolom2 }}</td>
          <td class="px-4 py-1 text-right">
            <!-- action buttons -->
          </td>
        </tr>
      </tbody>
    </table>
  </div>

</div>
```

Default rows per page: **25**.

---

## Rule 2: Date Input dan Display

```vue
<!-- INPUT — selalu DateField.vue, v-model = ISO string (YYYY-MM-DD) -->
<DateField v-model="tanggal" />
<!-- tanggal.value = "2026-01-15" (ISO, bukan localized) -->

<!-- DISPLAY — selalu dmy() wrapper -->
<template #body="{ data }">{{ dmy(data.tanggal) }}</template>
<!-- Output: "15-01-2026" -->

<!-- JANGAN inline format: -->
{{ new Date(data.tanggal).toLocaleDateString() }}  <!-- SALAH -->
{{ data.tanggal.split('-').reverse().join('-') }}   <!-- SALAH -->
```

```typescript
import { dmy, dmyShort } from '@/shared/utils/date'
import DateField from '@/shared/components/DateField.vue'
```
> Gunakan `dmyShort()` untuk format tanggal ringkas di header (`DD Mmm YYYY`, bulan Indonesia); untuk tabel/display standar selalu gunakan `dmy()` (`DD-MM-YYYY`).

---

## Rule 3: HTTP Client

```typescript
// BENAR:
import { GET, POST, blob } from '@/shared/api/client'

const res = await GET<{ rows: Item[]; pagination: Pagination }>(
  '/api/finance/master/cash',
  { page: 1, limit: 25 }
)
// res langsung berisi payload.data (client.ts sudah unwrap)

// POST — field English snake_case
await POST('/api/finance/master/cash', { date: '2026-01-15', amount: 100000 })

// Download file — path & param English (begin/end)
const b = await blob('/api/finance/report/cash-daily/export.xlsx', { begin, end })
downloadBlob(b, 'cash-daily.xlsx')

// JANGAN:
const res = await fetch('/api/...')
import axios from 'axios'
```

---

## Rule 4: Async Feedback Wajib

```typescript
// Pattern wajib — semua async operation:
const loading = ref(false)

async function save() {
  loading.value = true
  try {
    await POST('/api/...', payload.value)
    toast.add({ severity: 'success', summary: 'Berhasil', detail: 'Data disimpan', life: 3000 })
    formVisible.value = false
    await load()  // refresh list
  } catch (e) {
    toast.add({ severity: 'error', summary: 'Error', detail: 'Gagal menyimpan data', life: 3000 })
  } finally {
    loading.value = false  // HARUS di finally
  }
}
```

---

## Rule 5: Icons

```vue
<!-- BENAR — Lucide icons: -->
<script setup>
import { PlusIcon, PencilIcon, TrashIcon, SearchIcon, ChevronRightIcon } from 'lucide-vue-next'
</script>
<template>
  <Button><PlusIcon class="w-4 h-4 mr-1" /> Tambah</Button>
</template>

<!-- SALAH — PrimeIcons tidak dipakai: -->
<Button icon="pi pi-plus" />
<i class="pi pi-search" />
```

---

## Rule 5b: Permission Guard dengan usePermission

Sejak 2026-06-23, akses per-menu menggunakan **5 aksi** (view/tambah/edit/hapus/detail).
Gunakan `usePermission()` composable untuk menyembunyikan tombol sesuai aksi yang diizinkan role.

```typescript
import { usePermission } from '@/shared/composables/usePermission'

// Di <script setup>:
const { canView, canAdd, canEdit, canDelete, canDetail } = usePermission('finance.transactions.fund_collection')
```

```vue
<!-- Di template — v-if sesuai aksi: -->
<Button v-if="canAdd" @click="openAdd">Tambah</Button>
<Button v-if="canEdit" @click="edit(row)">Edit</Button>
<Button v-if="canDelete" @click="del(row)">Hapus</Button>
<router-link v-if="canDetail" :to="detailRoute(row)">Detail</router-link>
```

**Backward compat:** `auth.hasMenu(key)` dan `auth.menus.includes(key)` masih bekerja
dan cek `view` access. Gunakan `usePermission` untuk granularity aksi.

**Jangan gunakan** `window.confirm()` — Rule 9 melarang ini. Untuk navigation guard
(unsaved changes), gunakan pattern promise-based + `Modal.vue`:

```typescript
const showConfirmModal = ref(false)
let confirmResolve: ((v: boolean) => void) | null = null

function confirmUnsaved(msg: string): Promise<boolean> {
  confirmMessage.value = msg
  showConfirmModal.value = true
  return new Promise(resolve => { confirmResolve = resolve })
}
function onConfirmOk()     { showConfirmModal.value = false; confirmResolve?.(true) }
function onConfirmCancel() { showConfirmModal.value = false; confirmResolve?.(false) }

// Dalam watch atau onBeforeRouteLeave (async):
const ok = await confirmUnsaved('Ada perubahan belum disimpan.')
if (!ok) return
```

---

## Rule 6: Komponen UI yang Sudah Ada

Cek `shared/components/` sebelum buat komponen baru:

| Komponen | Import | Gunakan untuk |
|---|---|---|
| `Button` | `@/shared/components/Button.vue` | Semua tombol |
| `Input` | `@/shared/components/Input.vue` | Text input (`v-model` menerima `string \| number \| null`, mendukung `.number`/`.trim`) |
| `Select` | `@/shared/components/Select.vue` | Dropdown pendek (≤ ±15 opsi: status, bulan, valuta; `v-model` boleh number/null) |
| `AmountInput` | `@/shared/components/AmountInput.vue` | Input nominal uang (`v-model: number \| null`, pemisah ribuan otomatis) |
| `Card` | `@/shared/components/Card.vue` | Container card |
| `Alert` | `@/shared/components/Alert.vue` | Error/warning messages |
| `DateField` | `@/shared/components/DateField.vue` | Semua date input |
| `SearchSelect` | `@/shared/components/SearchSelect.vue` | Dropdown panjang dengan search (combobox) |
| `Modal` | `@/shared/components/Modal.vue` | Dialog/modal — dua pola: `<Modal v-if="show" @close="…">` + `#header`, atau `<Modal v-model:open="show" title="…" size="sm\|md\|lg\|xl\|2xl\|3xl">` (`#footer` opsional, auto scroll `max-h-[90vh]`) |
| `TablePagination` | `@/shared/components/TablePagination.vue` | Pagination display wrapper |

> Semua kontrol form (`Input`, `Select`, `SearchSelect`, `DateField`, `AmountInput`) memiliki tinggi seragam **`h-9`** agar sejajar dalam satu baris.

---

## Rule 9: Badge Status — Warna Standar

Gunakan palet yang konsisten untuk badge status di seluruh halaman:

```vue
<!-- Status Aktif / Non-aktif -->
<span
  class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
  :class="row.status === 'A'
    ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300'
    : 'bg-surface-muted text-muted'"
>
  {{ row.status === 'A' ? 'Aktif' : 'Tidak Aktif' }}
</span>

<!-- Tipe Induk/Detail (contoh is_detail) -->
<span
  class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
  :class="row.is_detail === 'F'
    ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300'
    : 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300'"
>
  {{ row.is_detail === 'F' ? 'Induk' : 'Detail' }}
</span>
```

**Palet badge yang dipakai proyek ini:**

| Nilai | Background | Text | Konteks |
|---|---|---|---|
| Aktif / Active | `bg-emerald-100 dark:bg-emerald-500/20` | `text-emerald-700 dark:text-emerald-300` | status='A' |
| Non-Aktif | `bg-surface-muted` | `text-muted` | status='N' |
| Induk / Group | `bg-blue-100 dark:bg-blue-500/20` | `text-blue-700 dark:text-blue-300` | is_detail='F' |
| Detail / Leaf | `bg-amber-100 dark:bg-amber-500/20` | `text-amber-700 dark:text-amber-300` | is_detail='T' |
| Pending | `bg-yellow-100 dark:bg-yellow-500/20` | `text-yellow-700 dark:text-yellow-300` | status=PENDING |
| Authorized | `bg-emerald-100 dark:bg-emerald-500/20` | `text-emerald-700 dark:text-emerald-300` | status=AUTHORIZED |
| Rejected | `bg-red-100 dark:bg-red-500/20` | `text-red-700 dark:text-red-300` | status=REJECTED |

> **Jangan** gunakan `green`/`gray` — selalu `emerald`/`zinc`.

---

## Rule 10: Modal — Ukuran & Padding Standar

```vue
<!-- BENAR — struktur modal CRUD: -->
<div class="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4">
  <div class="bg-background rounded-xl shadow-xl flex flex-col max-h-[90vh] w-full max-w-2xl">

    <!-- Header -->
    <div class="flex items-center justify-between px-6 py-4 border-b border-border shrink-0">
      <h2 class="text-sm font-semibold">Judul Modal</h2>
      <button @click="$emit('close')" class="text-muted-foreground hover:text-foreground">
        <X class="w-4 h-4" />
      </button>
    </div>

    <!-- Body -->
    <div class="px-6 py-5 overflow-y-auto space-y-4">
      <!-- fields — grid 2 kolom di desktop: -->
      <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <div class="flex flex-col gap-1">
          <label class="text-xs font-medium">Label <span class="text-red-500">*</span></label>
          <input class="h-9 w-full rounded-lg px-2.5 text-xs border border-border
                         bg-background focus:outline-none focus:ring-1 focus:ring-ring" />
        </div>
      </div>
    </div>

    <!-- Footer -->
    <div class="flex justify-end gap-2 px-6 py-3 border-t border-border shrink-0">
      <Button variant="outline" size="sm" @click="$emit('close')">Batal</Button>
      <Button size="sm" :disabled="loading" @click="submit">
        {{ loading ? 'Menyimpan...' : 'Simpan' }}
      </Button>
    </div>

  </div>
</div>
```

**Standar modal:**
- Overlay: `bg-black/40` (bukan `/50`)
- Lebar: `max-w-2xl` untuk form CRUD, `max-w-sm` untuk konfirmasi/delete
- Padding header: `px-6 py-4`
- Padding body: `px-6 py-5`
- Padding footer: `px-6 py-3`
- Input: `h-9 rounded-lg px-2.5 text-xs`
- Field pairs: `grid grid-cols-1 sm:grid-cols-2 gap-4`

---

## Rule 11: Tabel — Padding & Typography Standar

```vue
<table class="w-full text-sm">
  <!-- Header: text-2xs, py-2, font-medium -->
  <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
    <tr>
      <th class="px-4 py-2 text-left font-medium">Label</th>
      <th class="px-4 py-2 text-right font-medium w-24">Aksi</th>
    </tr>
  </thead>
  <!-- Rows: py-1, text-xs -->
  <tbody class="divide-y divide-border">
    <tr class="hover:bg-muted/30 transition-colors">
      <td class="px-4 py-1 text-xs">nilai</td>
      <td class="px-4 py-1 text-right">
        <!-- action buttons -->
      </td>
    </tr>
  </tbody>
</table>
```

**Standar tabel:**
- Header: `text-2xs py-2` — BUKAN `text-xs py-2.5`
- Data row: `py-1 text-xs` — BUKAN `py-2.5`
- Row hover: `hover:bg-muted/30 transition-colors`
- Loading/empty colspan selalu full + `py-8 text-center text-muted-foreground text-xs`

---

## Rule 12: Form Input / Create Page — Standar (referensi: Transaksi Umum)

Semua halaman input/Create dan modal form **wajib** mengikuti style ini.
Referensi kanonik: `modules/finance/views/transaction/general/GeneralTransactionCreateView.vue`.
Palet: **slate** (netral) + **indigo** (fokus/aksen) + **emerald** (simpan/positif) + **red** (hapus/negatif).

### 12.1 Kerangka halaman

```vue
<template>
  <div class="p-3 sm:p-4 space-y-3">
    <!-- Tombol kembali (judul halaman ada di breadcrumb header — JANGAN tambah <h1>) -->
    <div class="flex items-center gap-2">
      <button
        class="flex items-center gap-1 rounded px-2 py-1 text-xs text-muted hover:bg-surface-muted hover:text-foreground"
        @click="router.push({ name: 'finance-...' })"
      >
        <ArrowLeft class="h-3.5 w-3.5" /> Kembali
      </button>
    </div>

    <Alert v-if="formError" variant="destructive">{{ formError }}</Alert>

    <!-- Card-card form di sini -->
  </div>
</template>
```

### 12.2 Card form — header gelap

```vue
<div class="rounded-lg border border-border bg-surface overflow-hidden">
  <!-- Header bar gelap: bg-slate-800 (utama) / bg-slate-700 (sekunder) -->
  <div class="flex items-center justify-between bg-slate-800 px-4 py-2">
    <h2 class="font-bold text-xs tracking-widest text-white uppercase">Judul Card</h2>
    <!-- badge status opsional di kanan -->
    <span class="bg-slate-600 text-white text-xs px-2 py-0.5 rounded">DRAFT</span>
  </div>
  <!-- Body -->
  <div class="p-4 space-y-3">
    <!-- field di sini -->
  </div>
</div>
```

### 12.3 Field — label + input

```vue
<div>
  <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">
    Label Field <span class="text-red-500">*</span>
  </label>

  <!-- Text input -->
  <input
    v-model="x"
    placeholder="Opsional"
    class="w-full rounded border border-border px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
  />

  <!-- Textarea (selalu resizable vertikal) -->
  <textarea
    v-model="keterangan"
    rows="3"
    class="w-full border border-border rounded px-3 py-1.5 text-sm text-foreground placeholder:text-subtle focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 resize-y min-h-[72px]"
  />

  <!-- Tanggal — selalu DateField (lihat Rule 2) -->
  <DateField v-model="tanggal" />

  <!-- Dropdown panjang (rekening, produk, program, donatur, COA) — selalu SearchSelect.
       JANGAN bikin pola "input + tombol Cari + list" manual. -->
  <SearchSelect v-model="selectedValue" :options="options" placeholder="Cari kode / nama..." />

  <!-- Dropdown pendek/enum tetap pakai <select> dengan style yang sama -->
  <select v-model="enumVal" class="w-full rounded border border-border px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500">
    <option v-for="o in OPTS" :key="o.value" :value="o.value">{{ o.label }}</option>
  </select>
</div>
```

Pola `SearchSelect`: `*SelectedValue = shallowRef('')` + `*Options = computed(() => rows.map(r => ({ value, label })))`
+ `load*Options()` muat di awal (mount / buka drawer) + `watch(*SelectedValue)` sinkron ke field yang disimpan.

### 12.4 Tombol aksi — Batal & Simpan

```vue
<div class="flex gap-2 pt-1">
  <button
    class="flex-1 border-2 border-border-strong text-secondary font-semibold hover:bg-surface-muted px-4 py-2 rounded text-sm"
    @click="router.push({ name: 'finance-...' })"
  >Batal</button>
  <button
    class="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white font-bold px-6 py-2 rounded text-sm shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
    :disabled="saving || !valid"
    @click="submitForm"
  >{{ saving ? 'Menyimpan...' : 'Simpan' }}</button>
</div>
```

### 12.5 Ikon aksi baris (edit/hapus) di tabel detail

```vue
<button aria-label="Edit" class="rounded p-1.5 text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 hover:text-indigo-700 dark:hover:text-indigo-300" title="Edit" @click="...">
  <Pencil class="h-4 w-4" aria-hidden="true" />
</button>
<button aria-label="Hapus" class="rounded p-1.5 text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 hover:text-red-700 dark:hover:text-red-300" title="Hapus" @click="...">
  <Trash2 class="h-4 w-4" aria-hidden="true" />
</button>
```

### 12.6 Ringkasan token

| Elemen | Kelas |
|---|---|
| Wrapper halaman | `p-3 sm:p-4 space-y-3` |
| Card | `rounded-lg border border-border bg-surface overflow-hidden` |
| Header card (utama/sekunder) | `bg-slate-800` / `bg-slate-700` + `px-4 py-2` |
| Judul header card | `font-bold text-xs tracking-widest text-white uppercase` |
| Body card | `p-4 space-y-3` |
| Label field | `mb-1 block text-xs font-semibold text-muted uppercase tracking-wide` |
| Wajib | `<span class="text-red-500">*</span>` |
| Input/select | `rounded border border-border px-3 py-1.5 text-sm focus:ring-2 focus:ring-indigo-500` |
| Textarea | + `resize-y min-h-[72px]` |
| Tombol Simpan | `bg-emerald-600 hover:bg-emerald-700 text-white font-bold` |
| Tombol Batal | `border-2 border-border-strong text-secondary font-semibold` |
| Ikon edit / hapus | `text-indigo-500` `Pencil` / `text-red-500` `Trash2`, `h-4 w-4`, `p-1.5` |

> Layout split (header kiri sticky + tabel detail kanan) **khusus** transaksi multi-baris
> (jurnal/Transaksi Umum). Form satu-entitas cukup card tunggal/2-kolom — tetap pakai token di atas.

---

## Rule 13: Page Scaffold & Routing — Standar Membuat Halaman Baru

Setiap halaman baru wajib lewat 3 langkah yang **harus sinkron** (3-way consistency):

1. **`shared/constants/menu-keys.ts`** — daftarkan key di `MENU_KEYS` (bahasa Inggris, mis. `finance.cash`).
2. **`modules/{domain}/routes.ts`** — tambah route bernama (named route, kebab, prefix domain Inggris). Route **tidak** masuk `app/router/index.ts` langsung — masuk ke file routes modul yang sudah di-spread di `app/router/index.ts`. `src/types/router.d.ts` mengaugmentasi `RouteMeta.menu_key?: MenuKey`, sehingga literal string divalidasi langsung oleh `vue-tsc --noEmit` (**JANGAN** tulis `as MenuKey`):
   ```ts
   // modules/finance/routes.ts
   {
     path: '/finance/master/cash/create',
     name: 'finance-cash-create',
     component: () => import('./views/master/cash/CashCreateView.vue'),
     meta: { title: 'Tambah Kas', menu_key: 'finance.cash', domain: 'finance' },
   },
   ```
3. **seed SQL** (`infra/db/migrations/seed/{slug}-seed.sql`) — `isf_auth.menu` + `isf_auth.role_menu_permission` (ditangani `nuwis-seed-gen`).

### `meta` wajib
- `title` — **string ini yang muncul di breadcrumb** app header. Wajib diisi & deskriptif.
- `menu_key` — `MenuKey` literal (dicek langsung oleh `vue-tsc` via `src/types/router.d.ts`, tanpa `as MenuKey`); dipakai guard `beforeEach` untuk RBAC (Rule 8).
- `public: true` / `requiresNoTenant: true` hanya untuk login/no-tenant.

### Breadcrumb — JANGAN render judul halaman sendiri
App shell (`AppHeader.vue`) **otomatis** menampilkan breadcrumb `Induk / Judul`
dari `meta.title` + prefix nama route (`parentMap`: `finance-…`→domain). Maka:

- **JANGAN** ada `<PageHeader>` atau `<h1>` judul di halaman — itu duplikat breadcrumb.
- **List page**: langsung render card tabel (Rule 1). Tanpa judul.
- **Create / Detail page**: awali dengan **tombol Kembali** saja (Rule 12.1), bukan judul.
  Sub-judul/mode ("Edit"/"Input") boleh sebagai teks kecil `text-xs text-subtle`.
- Beri nama route dengan prefix domain yang sudah ada (`finance-`, `dashboard-`, `parameter-`,
  `admin-`, `profile-`) agar breadcrumb induk benar. Jika butuh crumb eksplisit, set
  `meta.breadcrumb: string[]` (didukung AppHeader, default tidak dipakai).

### Pilih kerangka per jenis halaman
| Jenis halaman | Ikuti |
|---|---|
| Daftar/List (tabel + paginasi) | **Rule 1** (paginasi di atas, 1 card) + **Rule 11** (tabel) |
| Form input / Create / Edit | **Rule 12** (card header gelap, token slate/indigo) |
| Modal CRUD | **Rule 10** (shell) + **Rule 12** (isi field) |
| Laporan / Report | **Rule 7** (no auto-load, tombol Tampilkan) |

### Async, RBAC, tanggal, ikon
Selalu: feedback async (Rule 4), `v-if` dari `auth.menus`+`MENU_KEYS` (Rule 8),
`DateField`/`dmy()` (Rule 2), Lucide (Rule 5), `shared/api/client` (Rule 3).

> Referensi halaman yang sudah sesuai standar: List → `*ListView.vue` mana pun di
> `modules/finance/views/`; Form → `modules/finance/views/transaction/general/GeneralTransactionCreateView.vue`
> dan `modules/finance/views/transaction/fund-distribution/FundDistributionCreateView.vue`.

---

## Rule 7: Report Page — Tidak Auto-Load

```vue
<script setup>
// BENAR — report page tidak auto-load:
const hasData = ref(false)  // false sampai user klik Tampilkan
const rows = ref([])

async function tampilkan() {
  // load data hanya saat user klik
  loading.value = true
  try {
    const res = await GET('/api/finance/report/...', { begin, end })
    rows.value = res.rows
    hasData.value = true
  } finally {
    loading.value = false
  }
}

// TIDAK ada onMounted(load) untuk report page
</script>

<template>
  <!-- State kosong sebelum user klik: -->
  <div v-if="!hasData" class="flex items-center justify-center h-48 text-muted-foreground">
    Pilih periode dan klik "Tampilkan" untuk melihat laporan
  </div>

  <!-- Export disabled sampai ada data: -->
  <Button :disabled="!hasData" @click="exportXlsx">Export Excel</Button>
```

---

## Rule 8: Role-Based UI

```vue
<script setup lang="ts">
import { useAuthStore } from '@/app/stores/auth.store'
import { usePermission } from '@/shared/composables/usePermission'

const auth = useAuthStore()
const { canAdd } = usePermission('finance.transactions.fund_collection')
</script>

<template>
  <!-- BENAR — v-if via usePermission() atau auth.hasMenu(): -->
  <Button v-if="canAdd">Tambah</Button>
  <Button v-if="auth.hasMenu('finance.monitoring.authorization')">Otorisasi</Button>

  <!-- SALAH — CSS hide: -->
  <Button :style="{ display: canAdd ? 'block' : 'none' }">  <!-- JANGAN -->

  <!-- SALAH — computed dari role: -->
  <Button v-if="auth.roles.includes('ADMIN')">  <!-- Gunakan menus[], bukan roles[] -->
</template>
```

---

## Rule 14: Theme Tokens, Dark Mode, Typography & Accessibility (WAJIB)

Sumber: `src/styles.css`. Dark mode **didukung penuh** — token otomatis berganti nilai di `.dark`, jadi gunakan token semantik dan **jangan** menulis pasangan `dark:` untuk warna netral.

| Kebutuhan | Kelas | ≈ lama |
|---|---|---|
| Teks utama | `text-foreground` | zinc/slate-700…900 |
| Teks sekunder | `text-secondary` | zinc/slate-600 |
| Label, keterangan, count bar | `text-muted` | zinc/slate-500 |
| Placeholder, ikon redup, empty state | `text-subtle` | zinc/slate-300…400 |
| Latar halaman | `bg-background` | — |
| Kartu, tabel, toolbar, input | `bg-surface` | `bg-white` |
| Header tabel, hover baris, disabled | `bg-surface-muted` | zinc/slate-50…100 |
| Garis default (`border` tanpa warna) | `border-border` | zinc/slate-100…200 |
| Border input / kontrol | `border-border-strong` | zinc/slate-300…400 |

- ❌ **Jangan** pakai `zinc-*` / `slate-*` / `gray-*` / `neutral-*` / `stone-*` / `bg-white` untuk warna netral.
  Pengecualian: elemen yang **selalu gelap** (pita judul form `bg-slate-800`, domain rail) — beri class `dark` pada kontainernya.
- **Tint warna** (badge, alert, item aktif) wajib berpasangan dengan `dark:` (`bg-blue-50 dark:bg-blue-500/15 text-blue-700 dark:text-blue-300`).
- **Chart**: jangan hardcode hex — gunakan `useChartTheme()` (`@/shared/composables/useChartTheme`), palet `--color-chart-1..8` di `:root`.
- **Tipografi**: font **Inter** (self-host). Skala teks data: sel tabel `text-xs` (12px), header tabel/badge/caption `text-2xs` (11px). ❌ **Jangan** pakai `text-[Npx]` arbitrer.
- **Inline `style="..."` dilarang** — gunakan kelas Tailwind (mis. `<Column class="min-w-[9rem] text-right">`).
- **Aksesibilitas**: tombol ikon-saja wajib punya `aria-label` dan `<Icon aria-hidden="true" />`; modal pakai `role="dialog"` + `aria-labelledby`; baris tabel klik-able mendukung `tabindex="0"` + `@keydown.enter`.
- **Alias shadcn** (`text-muted-foreground`, `bg-muted`, `ring-ring`, `border-input`) ada untuk kompatibilitas kode lama; kode baru memakai token kanonik di tabel atas.

Cek otomatis dari `apps_{portal}/web-vue` (harus lulus 0 temuan dan tanpa error TS):
```bash
node scripts/codemod-visual-tokens.mjs --check
npx vue-tsc --noEmit
```

---

## API Response Shape

`shared/api/client.ts` sudah unwrap `payload.data` otomatis:

```typescript
// Backend return: { data: { rows: [...], pagination: {...} }, meta: {...} }
// client.ts extracting: res = payload.data
// Jadi di component kamu terima langsung:
const res = await GET<{ rows: Item[]; pagination: Pagination }>('/api/...')
res.rows       // ← langsung available
res.pagination // ← langsung available

// Single object:
const item = await GET<Item>('/api/.../1')
item.id  // ← langsung available
```

---

## TypeScript: Type Definitions

```typescript
// Define interface untuk rows:
interface {Resource}Row {
  id: number
  tanggal: string   // ISO YYYY-MM-DD (tampilkan dengan dmy())
  jumlah: number
  keterangan?: string
}

// Pagination interface (sudah ada di project):
interface Pagination {
  page: number
  limit: number
  total: number
  total_pages: number
}
```
