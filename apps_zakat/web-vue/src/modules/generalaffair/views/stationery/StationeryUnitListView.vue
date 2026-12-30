<script setup lang="ts">
import { Pencil, Plus, Power, Search } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'

import { api, ApiError } from '@/shared/api/client'
import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import Input from '@/shared/components/Input.vue'
import Modal from '@/shared/components/Modal.vue'
import Select from '@/shared/components/Select.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { usePermission } from '@/shared/composables/usePermission'
import { useToast } from '@/shared/composables/useToast'

import type { ListData } from '@/modules/generalaffair/components/stationery/stationery'

interface UnitRow {
  unit_id: number
  inv_unit_code: string
  inv_unit_name: string
  status: 'A' | 'N'
}

const BASE = '/api/generalaffair/stationery/units'
const toast = useToast()
const { canAdd, canEdit } = usePermission('generalaffair.parameter.stationery-unit')

const rows = ref<UnitRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalRec = shallowRef(0)
const totalPages = shallowRef(1)
const searchInput = shallowRef('')
const statusFilter = shallowRef<'A' | 'N' | 'all'>('all')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; void loadData() }, 300)
})
watch(statusFilter, () => { page.value = 1; void loadData() })
onBeforeUnmount(() => { if (searchTimer) clearTimeout(searchTimer) })

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const res = await api.get<ListData<UnitRow>>(BASE, {
      page: page.value,
      page_size: pageSize.value,
      search: searchInput.value.trim() || undefined,
      status: statusFilter.value,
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
const formOpen = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formLoading = shallowRef(false)
const formError = shallowRef<string | null>(null)
const editId = shallowRef<number | null>(null)
const form = ref({ inv_unit_code: '', inv_unit_name: '' })

function openCreate() {
  formMode.value = 'create'
  editId.value = null
  formError.value = null
  form.value = { inv_unit_code: '', inv_unit_name: '' }
  formOpen.value = true
}

function openEdit(row: UnitRow) {
  formMode.value = 'edit'
  editId.value = row.unit_id
  formError.value = null
  form.value = { inv_unit_code: row.inv_unit_code, inv_unit_name: row.inv_unit_name }
  formOpen.value = true
}

async function save() {
  const code = form.value.inv_unit_code.trim()
  const name = form.value.inv_unit_name.trim()
  if (!code || !name) { formError.value = 'Kode dan nama satuan wajib diisi'; return }
  formLoading.value = true
  formError.value = null
  try {
    const payload = { inv_unit_code: code, inv_unit_name: name }
    if (formMode.value === 'create') {
      await api.post(BASE, payload)
      toast.success('Satuan ATK berhasil ditambahkan')
    } else if (editId.value !== null) {
      await api.put(`${BASE}/${editId.value}`, payload)
      toast.success('Satuan ATK berhasil diperbarui')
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

// Toggle status
const togglingId = shallowRef<number | null>(null)
async function toggleStatus(row: UnitRow) {
  const next = row.status === 'A' ? 'N' : 'A'
  togglingId.value = row.unit_id
  try {
    await api.patch(`${BASE}/${row.unit_id}/status`, { status: next })
    toast.success(next === 'A' ? 'Satuan diaktifkan' : 'Satuan dinonaktifkan')
    await loadData()
  } catch (e) {
    toast.error(e instanceof ApiError ? e.message : 'Gagal mengubah status')
  } finally {
    togglingId.value = null
  }
}

onMounted(() => { void loadData() })
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Satuan Unit ATK" subtitle="Kelola satuan unit untuk alat tulis kantor.">
      <template #actions>
        <Button v-if="canAdd" size="sm" data-guide="stationery-unit.add" @click="openCreate">
          <Plus aria-hidden="true" class="w-3.5 h-3.5 mr-1" /> Tambah Satuan
        </Button>
      </template>
    </PageHeader>
    <div
      v-if="errorMsg"
      class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-4 py-3 text-sm text-red-700 dark:text-red-300"
    >
      {{ errorMsg }}
    </div>

    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="px-4 py-2.5 border-b border-border flex flex-wrap items-center justify-between gap-3" data-guide="stationery-unit.filters">
        <div class="flex flex-wrap items-center gap-3">
          <div class="relative w-56 max-sm:w-full">
            <Search aria-hidden="true" class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted" />
            <Input v-model="searchInput" class="w-full pl-8" placeholder="Cari kode / nama satuan..." aria-label="Cari satuan" />
          </div>
          <Select v-model="statusFilter" aria-label="Filter status" class="w-36">
            <option value="all">Semua Status</option>
            <option value="A">Aktif</option>
            <option value="N">Non-Aktif</option>
          </Select>
        </div>
      </div>

      <div class="px-4 py-2 border-b border-border flex flex-wrap items-center justify-between gap-2 gap-y-2" data-guide="stationery-unit.pagination">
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

      <div class="overflow-x-auto" data-guide="stationery-unit.table">
        <table v-stack-mobile class="data-table">
          <thead>
            <tr>
              <th class="w-40">Kode</th>
              <th>Nama Satuan</th>
              <th class="text-center w-28">Status</th>
              <th v-if="canEdit" class="text-right w-28">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td :colspan="canEdit ? 4 : 3" class="py-8 text-center text-muted">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td :colspan="canEdit ? 4 : 3" class="py-8 text-center text-muted italic">
                Tidak ada data yang ditemukan.
              </td>
            </tr>
            <tr v-for="(row, idx) in rows" :key="row.unit_id">
              <td class="font-mono text-secondary">{{ row.inv_unit_code }}</td>
              <td class="font-medium text-foreground">{{ row.inv_unit_name }}</td>
              <td class="text-center">
                <span
                  class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                  :class="row.status === 'A'
                    ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                    : 'bg-surface-muted text-muted'"
                >
                  {{ row.status === 'A' ? 'Aktif' : 'Non-Aktif' }}
                </span>
              </td>
              <td v-if="canEdit" class="text-right" :data-guide="idx === 0 ? 'stationery-unit.row-actions' : undefined">
                <div class="flex items-center justify-end gap-1">
                  <button
                    type="button"
                    aria-label="Edit"
                    title="Edit"
                    class="p-1.5 rounded text-indigo-500 hover:bg-indigo-50 dark:hover:bg-indigo-500/15 transition-colors"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-3.5 h-3.5" />
                  </button>
                  <button
                    type="button"
                    :aria-label="row.status === 'A' ? 'Nonaktifkan' : 'Aktifkan'"
                    :title="row.status === 'A' ? 'Nonaktifkan' : 'Aktifkan'"
                    :disabled="togglingId === row.unit_id"
                    class="p-1.5 rounded transition-colors disabled:opacity-50"
                    :class="row.status === 'A'
                      ? 'text-red-500 hover:bg-red-50 dark:hover:bg-red-500/15'
                      : 'text-emerald-600 dark:text-emerald-400 hover:bg-emerald-50 dark:hover:bg-emerald-500/15'"
                    @click="toggleStatus(row)"
                  >
                    <Power aria-hidden="true" class="w-3.5 h-3.5" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <Modal v-if="formOpen" :title="formMode === 'create' ? 'Tambah Satuan ATK' : 'Ubah Satuan ATK'" size="sm" @close="formOpen = false">
      <form class="space-y-4" @submit.prevent="save">
        <div
          v-if="formError"
          class="rounded-lg border border-red-200 dark:border-red-500/30 bg-red-50 dark:bg-red-500/15 px-3 py-2 text-xs text-red-700 dark:text-red-300"
        >
          {{ formError }}
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Kode Satuan *</label>
          <Input v-model="form.inv_unit_code" />
        </div>
        <div>
          <label class="mb-1 block text-xs font-medium text-muted">Nama Satuan *</label>
          <Input v-model="form.inv_unit_name" />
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
