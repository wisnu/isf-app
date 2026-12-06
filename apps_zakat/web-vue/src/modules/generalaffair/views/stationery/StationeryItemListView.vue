<script setup lang="ts">
import { Pencil, Plus, Search } from 'lucide-vue-next'
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'

import { useAuthStore } from '@/app/stores/auth.store'
import { api, ApiError } from '@/shared/api/client'
import BranchSelect from '@/shared/components/BranchSelect.vue'
import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import SearchSelect from '@/shared/components/SearchSelect.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'

import { asRows, type ListData } from '@/modules/generalaffair/components/stationery/stationery'

interface ItemRow {
  inv_id: number
  inv_code: string
  inv_name: string
  inv_unit_id: number | null
  unit_code: string | null
  unit_name: string | null
  stock_qty: number
  branch_code: string | null
}

interface UnitOption {
  unit_id: number
  inv_unit_code: string
  inv_unit_name: string
}

const BASE = '/api/generalaffair/stationery/items'
const auth = useAuthStore()
const toast = useToast()
const { canAdd, canEdit } = usePermission('generalaffair.parameter.stationery-item')
const isAllBranch = computed(() => auth.user?.branch_access === 'all')

const rows = ref<ItemRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalRec = shallowRef(0)
const totalPages = shallowRef(1)
const searchInput = shallowRef('')
const branchFilter = shallowRef('')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; void loadData() }, 300)
})
watch(branchFilter, () => { page.value = 1; void loadData() })
onBeforeUnmount(() => { if (searchTimer) clearTimeout(searchTimer) })

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<ListData<ItemRow>>(BASE, {
      page: page.value,
      page_size: pageSize.value,
      search: searchInput.value.trim() || undefined,
      branch: isAllBranch.value ? (branchFilter.value || undefined) : undefined,
    })
    rows.value = res.rows ?? []
    totalRec.value = res.pagination?.total ?? 0
    totalPages.value = Math.max(1, res.pagination?.total_pages ?? 1)
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
    rows.value = []
    toast.error(errorMsg.value)
  } finally {
    loading.value = false
  }
}

function prevPage() { if (page.value > 1) { page.value--; void loadData() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; void loadData() } }
function changePageSize(s: number) { pageSize.value = s; page.value = 1; void loadData() }

// Form
const units = ref<UnitOption[]>([])
const unitOptions = computed(() =>
  units.value.map(u => ({ value: u.unit_id, label: `${u.inv_unit_code} — ${u.inv_unit_name}` })),
)

async function loadUnits() {
  try {
    units.value = asRows<UnitOption>(await api.get<unknown>('/api/generalaffair/stationery/units/lookup'))
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal memuat daftar satuan')
  }
}

const formOpen = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formLoading = shallowRef(false)
const formError = shallowRef<string | null>(null)
const editId = shallowRef<number | null>(null)
const form = ref<{ inv_code: string; inv_name: string; inv_unit_id: number | '' }>({
  inv_code: '', inv_name: '', inv_unit_id: '',
})

async function openCreate() {
  formMode.value = 'create'
  editId.value = null
  formError.value = null
  form.value = { inv_code: '', inv_name: '', inv_unit_id: '' }
  formOpen.value = true
  await loadUnits()
}

async function openEdit(row: ItemRow) {
  formMode.value = 'edit'
  editId.value = row.inv_id
  formError.value = null
  form.value = { inv_code: row.inv_code, inv_name: row.inv_name, inv_unit_id: row.inv_unit_id ?? '' }
  formOpen.value = true
  await loadUnits()
}

async function save() {
  const code = form.value.inv_code.trim()
  const name = form.value.inv_name.trim()
  if (!code || !name) { formError.value = 'Kode dan nama ATK wajib diisi'; return }
  if (form.value.inv_unit_id === '') { formError.value = 'Satuan wajib dipilih'; return }
  formLoading.value = true
  formError.value = null
  try {
    const payload = { inv_code: code, inv_name: name, inv_unit_id: form.value.inv_unit_id }
    if (formMode.value === 'create') {
      await api.post(BASE, payload)
      toast.success('ATK berhasil ditambahkan')
    } else if (editId.value !== null) {
      await api.put(`${BASE}/${editId.value}`, payload)
      toast.success('ATK berhasil diperbarui')
    }
    formOpen.value = false
    await loadData()
  } catch (e) {
    formError.value = e instanceof ApiError ? e.message : 'Gagal menyimpan data'
    toast.error(formError.value)
  } finally {
    formLoading.value = false
  }
}

onMounted(() => { void loadData() })
</script>

<template>
  <div class="space-y-4">
    <div
      v-if="errorMsg"
      class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300"
    >
      {{ errorMsg }}
    </div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-3">
          <div class="relative w-56">
            <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
            <Input v-model="searchInput" class="w-full pl-8" placeholder="Cari kode / nama ATK..." aria-label="Cari ATK" />
          </div>
          <div v-if="isAllBranch" class="w-52">
            <BranchSelect v-model="branchFilter" endpoint="/api/generalaffair/stationery/branches/lookup" placeholder="Semua Cabang" />
          </div>
        </div>
        <Button v-if="canAdd" size="sm" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Tambah ATK
        </Button>
      </div>

      <div class="px-4 py-2 border-b border-border flex items-center justify-between gap-2">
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
          :loading="loading"
          @prev="prevPage"
          @next="nextPage"
          @update:page-size="changePageSize"
        />
      </div>

      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead class="text-2xs text-muted uppercase tracking-widest bg-surface-muted border-b border-border">
            <tr>
              <th class="px-4 py-2 text-left font-medium w-40">Kode</th>
              <th class="px-4 py-2 text-left font-medium">Nama ATK</th>
              <th class="px-4 py-2 text-left font-medium">Satuan</th>
              <th class="px-4 py-2 text-right font-medium">Stok</th>
              <th class="px-4 py-2 text-left font-medium">Cabang</th>
              <th v-if="canEdit" class="px-4 py-2 text-right font-medium w-20">Aksi</th>
            </tr>
          </thead>
          <tbody class="divide-y divide-border">
            <tr v-if="loading">
              <td :colspan="canEdit ? 6 : 5" class="px-4 py-8 text-center text-muted text-xs">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td :colspan="canEdit ? 6 : 5" class="px-4 py-8 text-center text-muted text-xs italic">
                Tidak ada data yang ditemukan.
              </td>
            </tr>
            <tr v-for="row in rows" :key="row.inv_id" class="hover:bg-surface-muted/60 transition-colors">
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.inv_code }}</td>
              <td class="px-4 py-1 text-xs font-medium text-foreground">{{ row.inv_name }}</td>
              <td class="px-4 py-1 text-xs text-secondary">{{ row.unit_name || row.unit_code || '—' }}</td>
              <td class="px-4 py-1 text-xs text-right tabular-nums">{{ row.stock_qty }}</td>
              <td class="px-4 py-1 text-xs font-mono text-secondary">{{ row.branch_code || 'Semua' }}</td>
              <td v-if="canEdit" class="px-4 py-1 text-right">
                <button
                  type="button"
                  aria-label="Edit"
                  title="Edit"
                  class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                  @click="openEdit(row)"
                >
                  <Pencil aria-hidden="true" class="w-3.5 h-3.5" />
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Modal v-if="formOpen" :title="formMode === 'create' ? 'Tambah ATK' : 'Ubah ATK'" size="md" @close="formOpen = false">
      <form class="space-y-4" @submit.prevent="save">
        <div
          v-if="formError"
          class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300"
        >
          {{ formError }}
        </div>
        <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Kode ATK *</label>
            <Input v-model="form.inv_code" />
          </div>
          <div>
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Satuan *</label>
            <SearchSelect v-model="form.inv_unit_id" :options="unitOptions" placeholder="Pilih satuan..." />
          </div>
          <div class="sm:col-span-2">
            <label class="mb-1 block text-xs font-semibold text-muted uppercase tracking-wide">Nama ATK *</label>
            <Input v-model="form.inv_name" />
          </div>
        </div>
      </form>
      <template #footer>
        <div class="flex justify-end gap-2">
          <Button variant="outline" size="sm" :disabled="formLoading" @click="formOpen = false">Batal</Button>
          <Button size="sm" :disabled="formLoading" @click="save">{{ formLoading ? 'Menyimpan...' : 'Simpan' }}</Button>
        </div>
      </template>
    </Modal>
  </div>
</template>
