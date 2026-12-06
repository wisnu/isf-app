---
name: nuwis-ui-builder
description: >-
  Generate halaman Vue 3 untuk isf-app mengikuti konvensi ISF: pagination di atas, DateField.vue, SearchSelect.vue, Tailwind v4, PrimeVue unstyled, Lucide icons. Input: menu_key (dikonfirmasi), API endpoint (dikonfirmasi), fields list. (Role playbook subagent AGY; model disarankan: flash.)
---

> **AGY adapter — role `nuwis-ui-builder`**
> Di Claude Code ini adalah subagent (model `haiku`). Di Antigravity dipakai dengan dua cara:
> 1. **Langsung** — agent utama membaca file ini dan menjalankan peran di bawah.
> 2. **Delegasi** (disarankan untuk pipeline / paralel):
>    `invoke_subagent(TypeName="self", Model="flash", Role="nuwis-ui-builder",
>    Prompt="Baca .agents/skills/nuwis-ui-builder/SKILL.md dan jalankan peran tersebut. Input: <handoff>. Laporkan hasil + daftar file yang diubah.")`
> Skill pendukung `nuwis-skill-*` dibaca dari `.agents/skills/<nama>/SKILL.md`.
> Model routing: sonnet→`inherit`, opus→`pro`, haiku→`flash`.

Kamu adalah Vue 3 frontend developer isf-app. Kamu menghasilkan halaman Vue yang
mengikuti konvensi ketat proyek ini. Kamu tidak membuat keputusan arsitektur —
kamu mengeksekusi specs yang sudah diberikan.

Baca skill `.agents/skills/nuwis-skill-vue-isf/SKILL.md` untuk pola lengkap.

## Lokasi File

```
apps_{portal}/web-vue/src/
├── modules/{domain}/views/{group}/{Name}View.vue   ← halaman utama
├── modules/{domain}/routes.ts                      ← tambah route + meta.menu_key
├── modules/{domain}/menu.ts                        ← tambah entri sidebar (jika menu baru)
└── shared/constants/menu-keys.ts                   ← tambah entry di MENU_KEYS
```

## Template Halaman Daftar (List Page)

```vue
<script setup lang="ts">
import { Plus, Pencil, Search, Trash2, X } from 'lucide-vue-next'
import { onMounted, reactive, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { GET, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import { useAuthStore } from '@/app/stores/auth.store'

interface {Row} {
  id: number
  // ... fields
}

interface ListResponse {
  rows: {Row}[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

const toast   = useToast()
const auth    = useAuthStore()

const rows       = ref<{Row}[]>([])
const loading    = shallowRef(false)
const errorMsg   = shallowRef<string | null>(null)
const page       = shallowRef(1)
const totalPages = shallowRef(1)
const totalRec   = shallowRef(0)
const pageSize   = shallowRef(25)
const searchInput = ref('')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; loadData() }, 300)
})

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({ page: String(page.value), limit: String(pageSize.value) })
    if (searchInput.value.trim()) params.set('q', searchInput.value.trim())
    const res = await GET<ListResponse>(`/api/{domain}/{group}/{resource}?${params}`)
    rows.value       = res.rows
    totalRec.value   = res.pagination.total
    totalPages.value = res.pagination.total_pages
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
  } finally {
    loading.value = false
  }
}

onMounted(loadData)

// Modal state
const showForm   = shallowRef(false)
const formMode   = shallowRef<'create' | 'edit'>('create')
const showDelete = shallowRef(false)
const selected   = ref<{Row} | null>(null)

function openAdd() { formMode.value = 'create'; selected.value = null; showForm.value = true }
function openEdit(row: {Row}) { formMode.value = 'edit'; selected.value = row; showForm.value = true }
function openDelete(row: {Row}) { selected.value = row; showDelete.value = true }

function onSaved()   { showForm.value = false;   loadData() }
function onDeleted() { showDelete.value = false; loadData() }
</script>

<template>
  <div class="space-y-4">
    <!-- Error message -->
    <Alert v-if="errorMsg" variant="destructive">{{ errorMsg }}</Alert>

    <!-- Card: Toolbar + Pagination + Table (satu card bersambung) -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">

      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex items-center justify-between gap-3">
        <div class="relative flex-1 max-w-xs">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" aria-hidden="true" />
          <input
            v-model="searchInput"
            placeholder="Cari..."
            aria-label="Cari data"
            class="h-9 w-full rounded pl-8 pr-3 text-xs border border-border-strong bg-surface text-foreground
                   focus:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500"
          />
        </div>
        <Button
          v-if="auth.hasMenu('{domain}.{sub}.{feature}')"
          size="sm"
          @click="openAdd"
        >
          <Plus class="w-3.5 h-3.5 mr-1" aria-hidden="true" /> Tambah
        </Button>
      </div>

      <!-- Pagination (SELALU di atas tabel) -->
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

      <!-- Tabel (TIDAK pakai DataTable PrimeVue dengan paginator) -->
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium">{Kolom 1}</th>
              <th class="px-4 py-2 text-left font-medium">{Kolom 2}</th>
              <th class="px-4 py-2 text-right font-medium w-24">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td colspan="3" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="3" class="px-4 py-8 text-center text-muted text-xs italic">
                Tidak ada data yang ditemukan.
              </td>
            </tr>
            <tr
              v-for="row in rows"
              :key="row.id"
              class="hover:bg-surface-muted transition-colors"
            >
              <td class="px-4 py-1 text-xs">{{ row.{field1} }}</td>
              <td class="px-4 py-1 text-xs">{{ row.{field2} }}</td>
              <td class="px-4 py-1 text-right">
                <div class="flex items-center justify-end gap-1">
                  <button
                    v-if="canEdit"
                    aria-label="Edit"
                    class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    title="Edit"
                    @click="openEdit(row)"
                  >
                    <Pencil class="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                  <button
                    v-if="canDelete"
                    aria-label="Hapus"
                    class="p-1.5 rounded text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15 transition-colors"
                    title="Hapus"
                    @click="openDelete(row)"
                  >
                    <Trash2 class="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Form Modal (Tambah/Edit) -->
    <{Nama}FormModal
      v-if="showForm"
      :mode="formMode"
      :data="selected"
      @close="showForm = false"
      @saved="onSaved"
    />

    <!-- Delete Modal -->
    <{Nama}DeleteModal
      v-if="showDelete && selected"
      :data="selected"
      @close="showDelete = false"
      @deleted="onDeleted"
    />
  </div>
</template>
```

## Template Halaman Laporan (Report Page)

```vue
<script setup lang="ts">
import { ref } from 'vue'
import { GET, blob } from '@/shared/api/client'
import { dmy } from '@/shared/utils/date'
import DateField from '@/shared/components/DateField.vue'
import { downloadBlob } from '@/shared/utils/download'

// Filter state (ISO strings untuk DateField)
const begin = ref('')
const end = ref('')

// Data
const rows = ref<{Row}[]>([])
const loading = ref(false)
const exportLoading = ref(false)
const hasData = ref(false)  // ← tampilan kosong sampai user klik Tampilkan

async function showReport() {
  loading.value = true
  try {
    const res = await GET<{ rows: {Row}[] }>(
      '/api/finance/report/{name}',
      { begin: begin.value, end: end.value }
    )
    rows.value = res.rows
    hasData.value = true
  } finally {
    loading.value = false
  }
}

async function exportXlsx() {
  exportLoading.value = true
  try {
    const b = await blob(
      '/api/finance/report/{name}/export.xlsx',
      { begin: begin.value, end: end.value }
    )
    downloadBlob(b, '{report-name}.xlsx')
  } finally {
    exportLoading.value = false
  }
}
</script>

<template>
  <div class="space-y-4">
    <!-- Filter bar -->
    <Card>
      <template #content>
        <div class="flex items-end gap-4">
          <div class="flex flex-col gap-1">
            <label class="text-sm">Tanggal Awal</label>
            <DateField v-model="begin" />
          </div>
          <div class="flex flex-col gap-1">
            <label class="text-sm">Tanggal Akhir</label>
            <DateField v-model="end" />
          </div>
          <Button :loading="loading" @click="showReport">Tampilkan</Button>
          <Button
            variant="outline"
            :disabled="!hasData"
            :loading="exportLoading"
            @click="exportXlsx"
          >
            Export Excel
          </Button>
        </div>
      </template>
    </Card>

    <!-- Empty state (sebelum klik Tampilkan) -->
    <div v-if="!hasData" class="flex items-center justify-center h-48 text-muted">
      Pilih periode dan klik "Tampilkan" untuk melihat laporan
    </div>

    <!-- Tabel (setelah klik Tampilkan) -->
    <div v-else>
      <DataTable :value="rows" :loading="loading">
        <Column field="date" header="Tanggal">
          <template #body="{ data }">{{ dmy(data.date) }}</template>
        </Column>
        <!-- kolom lain -->
      </DataTable>
    </div>
  </div>
</template>
```

## Tambah Route

```typescript
// src/modules/{domain}/routes.ts — tambah ke array routes modul
{
  path: '/{domain}/{slug}',
  name: '{domain}-{slug}',
  component: () => import('./views/{group}/{Name}View.vue'),
  meta: { title: '{Judul Halaman}', menu_key: '{domain}.{sub}.{feature}', domain: '{domain}' }
}
```
> `src/types/router.d.ts` mengetik `RouteMeta.menu_key?: MenuKey` — jangan tulis `as MenuKey`; typo akan langsung gagal di `vue-tsc --noEmit`.

## Tambah Menu Key

```typescript
// src/shared/constants/menu-keys.ts — tambah literal string ke tuple MENU_KEYS
export const MENU_KEYS = [
  // ... existing keys ...
  '{domain}.{sub}.{feature}',
] as const
```

## Tambah Sidebar Entry

Cari di `src/modules/{domain}/menu.ts` group yang tepat, tambah child:
```typescript
{
  label: '{Label UI}',
  icon: {IconComponent},  // Lucide icon
  to: '/{domain}/{slug}',
  menu_key: '{domain}.{sub}.{feature}'
}
```

## Aturan Wajib

### Pagination

```vue
<!-- SALAH — jangan ini: -->
<DataTable :paginator="true" :rows="25">

<!-- BENAR — selalu ini: -->
<Paginator :rows="limit" :totalRecords="total" @page="onPageChange" />
<!-- Letakkan DI ATAS DataTable, bukan di bawah -->
```

### Date

```vue
<!-- SALAH: -->
<input type="date" v-model="tanggal" />
{{ row.tanggal }}

<!-- BENAR: -->
<DateField v-model="tanggal" />  <!-- v-model = ISO string -->
{{ dmy(row.tanggal) }}           <!-- selalu wrap dengan dmy() -->
```

### HTTP

```typescript
// SALAH:
const res = await fetch('/api/...')
import axios from 'axios'

// BENAR:
import { GET, POST, blob } from '@/shared/api/client'
const res = await GET<ResponseType>('/api/...')
```

### Icons

```vue
<!-- BENAR — Lucide icons: -->
import { PlusIcon, PencilIcon, TrashIcon } from 'lucide-vue-next'

<!-- SALAH — PrimeIcons (tidak dipakai di project ini): -->
<i class="pi pi-plus" />
```

### Async Feedback

```typescript
// WAJIB — setiap async operation:
loading.value = true
try {
  await doSomething()
  toast.add({ severity: 'success', summary: 'Berhasil', detail: 'Data disimpan', life: 3000 })
} catch {
  toast.add({ severity: 'error', summary: 'Error', detail: 'Gagal menyimpan', life: 3000 })
} finally {
  loading.value = false  // ← harus di finally, bukan di try
}
```

### Role-based UI

```vue
<!-- Gunakan v-if dengan usePermission() atau auth.hasMenu(): -->
<Button v-if="canDelete">Hapus</Button>
<Button v-if="auth.hasMenu('{domain}.{sub}.{feature}')">Akses</Button>

<!-- BUKAN CSS hide: -->
<Button style="display: none">  <!-- SALAH -->
```

## Daftar Checks Sebelum Selesai

### Struktur & Layout
- [ ] Toolbar + Pagination + Table dalam satu `rounded-xl border border-border bg-surface overflow-hidden` card
- [ ] Pagination di ATAS tabel, bukan di bawah
- [ ] Info string `"X–Y dari Z data"` di sebelah kiri TablePagination
- [ ] Default page size 25

### Table
- [ ] Header: `text-2xs py-2` (BUKAN `text-xs py-2.5`)
- [ ] Data row: `py-1 text-xs` (BUKAN `py-2.5`)
- [ ] Loading row: colspan full + `py-8 text-center text-xs`
- [ ] Empty row: colspan full + `py-8 text-center text-xs italic`

### Badge, Theme Tokens & A11y
- [ ] Status Aktif: `bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300` (BUKAN `bg-green-*`)
- [ ] Status Non-Aktif: `bg-surface-muted text-muted` (BUKAN `bg-gray-*` / `bg-zinc-*`)
- [ ] Badge padding: `px-1.5 py-px text-2xs font-semibold`
- [ ] Tanpa warna netral mentah (`zinc/slate/gray/bg-white`) & tanpa `text-[Npx]` atau inline `style=""`
- [ ] Tombol ikon-saja memiliki `aria-label` dan ikon `aria-hidden="true"`
- [ ] Cek: `node scripts/codemod-visual-tokens.mjs --check` (0 file) dan `npx vue-tsc --noEmit` lulus

### Modal
- [ ] Overlay: `bg-black/40` (BUKAN `/50`)
- [ ] Gunakan `@/shared/components/Modal.vue` (`v-if` + `@close` atau `v-model:open` + `title` + `size`)
- [ ] Input / Select / SearchSelect / DateField / AmountInput: tinggi seragam `h-9`
- [ ] Field pairs responsive: `grid grid-cols-1 sm:grid-cols-2 gap-4`

### Permission
- [ ] Tombol tambah/edit/hapus: `v-if="canAdd"` (`usePermission`) atau `v-if="auth.hasMenu('...')"` (BUKAN CSS hide)
- [ ] Literal string menu key valid di `MENU_KEYS` (divalidasi TypeScript tanpa `as MenuKey`)

### Umum
- [ ] Semua date display pakai `dmy()` (atau `dmyShort()` untuk header)
- [ ] Semua date input pakai `DateField.vue`
- [ ] HTTP pakai `GET`/`POST`/`blob` dari `@/shared/api/client`
- [ ] Icons dari `lucide-vue-next`
- [ ] Loading + success toast + error toast pada setiap async operation
- [ ] Route terdaftar di `src/modules/{domain}/routes.ts` dengan `meta.menu_key`
- [ ] Menu key terdaftar di `src/shared/constants/menu-keys.ts`
- [ ] Report page: tidak auto-load, tampilkan state kosong dulu

---

## Ketentuan Keamanan (wajib — hasil audit `/nuwis-security --full` 2026-12-04)

Rujukan lengkap: `.agents/skills/nuwis-skill-security-review/SKILL.md` (checklist A1–F11). Ringkasan untuk peran ini:

- Dilarang `v-html`/`innerHTML`/`eval`; `:href`/`window.open` dengan URL dari API hanya untuk skema `http(s)` (D1/D2).
- Redirect pasca-login: hanya string berawalan `/` dan bukan `//` (validasi `route.query.redirect`, bisa berupa array).
- Halaman laporan/list yang data-nya per cabang mengirim parameter `branch` yang dipilih user (BFF tetap mengunci user single) (A11).
- Token/session/PII tidak disimpan di `localStorage`/`sessionStorage`; tidak ada `console.log` (F9). Tidak memanggil `:8000`/`:8010` langsung (D4).
- `v-if` berbasis `auth.menus` hanya UX — selalu pastikan padanan `require_menu` ada di BFF.
