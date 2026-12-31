<script setup lang="ts">
import { Pencil, Plus, Search, Trash2, X } from 'lucide-vue-next'
import { onMounted, reactive, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import Input from '@/shared/components/Input.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import Tooltip from '@/shared/components/Tooltip.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { useAuthStore } from '@/app/stores/auth.store'
import BudgetOwnerFormModal from '@/modules/finance/components/parameter/BudgetOwnerFormModal.vue'
import BudgetOwnerDeleteModal from '@/modules/finance/components/parameter/BudgetOwnerDeleteModal.vue'

interface OwnerRow {
  owner_id: number
  owner_code: string
  owner_name: string
  level: number
  is_detail: string
  parent_owner_id: number | null
  status: string
}

interface ListResponse {
  rows: OwnerRow[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

const toast  = useToast()
const auth   = useAuthStore()

const rows       = ref<OwnerRow[]>([])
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
    const res = await api.get<ListResponse>(`/api/finance/master/parameter/budget-owner?${params}`)
    rows.value       = res.rows
    totalPages.value = res.pagination.total_pages || 1
    totalRec.value   = res.pagination.total
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
    rows.value = []
  } finally {
    loading.value = false
  }
}

function prevPage() { if (page.value > 1) { page.value--; loadData() } }
function nextPage() { if (page.value < totalPages.value) { page.value++; loadData() } }
function changePageSize(s: number) { pageSize.value = s; page.value = 1; loadData() }

// ── Modal state ───────────────────────────────────────────────────────────────

const formOpen    = shallowRef(false)
const deleteOpen  = shallowRef(false)
const modalMode   = shallowRef<'create' | 'edit'>('create')
const selectedRow = ref<OwnerRow | null>(null)

function openCreate() {
  modalMode.value = 'create'
  selectedRow.value = null
  formOpen.value = true
}

function openEdit(row: OwnerRow) {
  modalMode.value = 'edit'
  selectedRow.value = row
  formOpen.value = true
}

function openDelete(row: OwnerRow) {
  selectedRow.value = row
  deleteOpen.value = true
}

function onSaved() {
  formOpen.value = false
  loadData()
}

function onDeleted() {
  deleteOpen.value = false
  loadData()
}

onMounted(loadData)
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Pemilik Anggaran" subtitle="Master data pemilik / penanggung jawab anggaran">
      <template #actions>
        <Button
          v-if="auth.hasMenu('finance.parameter.budget_owner.create')"
          size="sm"
          class="gap-1.5 h-8 text-xs"
          data-guide="budget-owner.add"
          @click="openCreate"
        >
          <Plus class="w-3.5 h-3.5" />
          Tambah
        </Button>
      </template>
    </PageHeader>

    <!-- Error -->
    <div
      v-if="errorMsg"
      class="rounded-lg border border-red-200 bg-red-50 dark:bg-red-900/10 dark:border-red-800 px-4 py-3 text-sm text-red-700 dark:text-red-400"
    >
      {{ errorMsg }}
    </div>

    <!-- Card: Toolbar + Pagination + Table -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">

      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex items-center gap-3" data-guide="budget-owner.toolbar">
        <div class="relative flex-1 max-w-xs">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <Input
            size="sm"
            v-model="searchInput"
            type="text"
            placeholder="Cari kode / nama..."
            class="pl-8 pr-8"
          />
          <button aria-label="Hapus pencarian"
            v-if="searchInput"
            class="absolute right-2 top-1/2 -translate-y-1/2 text-muted-foreground hover:text-foreground"
            @click="searchInput = ''"
          >
            <X aria-hidden="true" class="w-3 h-3" />
          </button>
        </div>
      </div>

      <!-- Pagination (SELALU di atas tabel) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between flex-wrap gap-x-3 gap-y-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} pemilik
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="totalRec"
          :page-size="pageSize"
          @prev="prevPage"
          @next="nextPage"
          @update:page-size="changePageSize"
        />
      </div>

      <!-- Table -->
      <div class="overflow-x-auto">
        <table v-stack-mobile class="data-table">
          <thead>
            <tr>
              <th>Kode</th>
              <th data-guide="budget-owner.name">Nama Pemilik</th>
              <th class="text-center" data-guide="budget-owner.level">Level</th>
              <th class="text-center" data-guide="budget-owner.type">Tipe</th>
              <th class="text-center">Status</th>
              <th class="text-right w-20 col-actions" data-guide="budget-owner.actions">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="6" class="py-8 text-center text-muted-foreground">Memuat...</td>
            </tr>
            <tr v-else-if="rows.length === 0">
              <td colspan="6" class="py-8 text-center text-muted-foreground italic">Tidak ada pemilik anggaran yang ditemukan.</td>
            </tr>
            <tr
              v-for="row in rows"
              :key="row.owner_id"
            >
              <td class="font-mono">{{ row.owner_code }}</td>
              <td>
                <span
                  v-if="row.level > 1"
                  class="inline-block mr-1 text-muted-foreground"
                  :style="{ marginLeft: `${(row.level - 1) * 12}px` }"
                >↳</span>
                {{ row.owner_name }}
              </td>
              <td class="text-center tabular-nums text-muted-foreground">{{ row.level }}</td>
              <td class="text-center">
                <span
                  class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                  :class="row.is_detail === 'T'
                    ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400'
                    : 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400'"
                >
                  {{ row.is_detail === 'T' ? 'Detail' : 'Induk' }}
                </span>
              </td>
              <td class="text-center">
                <span
                  class="inline-flex items-center px-1.5 py-px rounded text-2xs font-semibold"
                  :class="row.status === 'A'
                    ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300'
                    : 'bg-surface-muted text-muted'"
                >
                  {{ row.status === 'A' ? 'Aktif' : 'Tidak Aktif' }}
                </span>
              </td>
              <td>
                <div class="flex items-center justify-end gap-1">
                  <Tooltip v-if="auth.hasMenu('finance.parameter.budget_owner.edit')" side="top">
                    <template #trigger>
                      <button aria-label="Ubah"
                        class="p-1.5 rounded hover:bg-muted text-muted-foreground hover:text-foreground transition-colors"
                        @click="openEdit(row)"
                      >
                        <Pencil aria-hidden="true" class="w-3.5 h-3.5" />
                      </button>
                    </template>
                    Ubah
                  </Tooltip>
                  <Tooltip v-if="auth.hasMenu('finance.parameter.budget_owner.delete')" side="top">
                    <template #trigger>
                      <button aria-label="Hapus"
                        class="p-1.5 rounded hover:bg-red-50 dark:hover:bg-red-500/15 text-muted-foreground hover:text-red-600 dark:hover:text-red-400 transition-colors"
                        @click="openDelete(row)"
                      >
                        <Trash2 aria-hidden="true" class="w-3.5 h-3.5" />
                      </button>
                    </template>
                    Hapus
                  </Tooltip>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- Modals -->
    <BudgetOwnerFormModal
      v-if="formOpen"
      :mode="modalMode"
      :initial-data="selectedRow"
      @close="formOpen = false"
      @saved="onSaved"
    />
    <BudgetOwnerDeleteModal
      v-if="deleteOpen"
      :row="selectedRow!"
      @close="deleteOpen = false"
      @deleted="onDeleted"
    />
  </div>
</template>
