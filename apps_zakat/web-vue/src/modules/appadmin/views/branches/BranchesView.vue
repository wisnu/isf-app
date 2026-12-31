<script setup lang="ts">
import { Pencil, Plus, Power, PowerOff, Search } from 'lucide-vue-next'
import { onMounted, ref, shallowRef, watch } from 'vue'

import Button from '@/shared/components/Button.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import Input from '@/shared/components/Input.vue'
import Select from '@/shared/components/Select.vue'
import { api } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { useAuthStore } from '@/app/stores/auth.store'
import type { MenuKey } from '@/shared/constants/menu-keys'

import BranchFormModal from '../../components/branches/BranchFormModal.vue'
import BranchStatusModal from '../../components/branches/BranchStatusModal.vue'
import { getBranchTypeLabel } from '../../components/branches/types'
import type { BranchDetail, BranchListItem } from '../../components/branches/types'

interface ListResponse {
  rows: BranchListItem[]
  pagination: { page: number; limit: number; total: number; total_pages: number }
}

const toast = useToast()
const auth = useAuthStore()

// List state
const rows = ref<BranchListItem[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)
const pageSize = shallowRef(25)
const searchInput = ref('')
const statusFilter = ref<'all' | 'active' | 'inactive'>('active')

let searchTimer: ReturnType<typeof setTimeout> | null = null
watch(searchInput, () => {
  if (searchTimer) clearTimeout(searchTimer)
  searchTimer = setTimeout(() => { page.value = 1; loadData() }, 300)
})

watch(statusFilter, () => {
  page.value = 1
  loadData()
})

async function loadData() {
  loading.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({ page: String(page.value), limit: String(pageSize.value) })
    if (searchInput.value.trim()) params.set('keyword', searchInput.value.trim())

    const statusActive = statusFilter.value === 'active' ? 'T' : statusFilter.value === 'inactive' ? 'F' : null
    if (statusActive) params.set('status_active', statusActive)

    const res = await api.get<ListResponse>(`/api/appadmin/branches?${params}`)
    rows.value = res.rows
    totalRec.value = res.pagination.total
    totalPages.value = res.pagination.total_pages
  } catch (e) {
    errorMsg.value = e instanceof Error ? e.message : 'Gagal memuat data cabang'
  } finally {
    loading.value = false
  }
}

onMounted(loadData)

// Modal state
const showForm = shallowRef(false)
const formMode = shallowRef<'create' | 'edit'>('create')
const formDetail = ref<BranchDetail | null>(null)
const statusAction = shallowRef<'activate' | 'deactivate' | null>(null)
const selectedRow = ref<BranchListItem | null>(null)

function openAdd() {
  formMode.value = 'create'
  formDetail.value = null
  showForm.value = true
}

async function openEdit(row: BranchListItem) {
  try {
    formDetail.value = await api.get<BranchDetail>(`/api/appadmin/branches/${row.branch_code}`)
    formMode.value = 'edit'
    showForm.value = true
  } catch (e) {
    toast.add({
      severity: 'error',
      summary: 'Error',
      detail: 'Gagal memuat detail cabang',
      life: 3000,
    })
  }
}

function openStatusConfirm(row: BranchListItem, action: 'activate' | 'deactivate') {
  selectedRow.value = row
  statusAction.value = action
}

function onFormSaved() { showForm.value = false; loadData() }
function onStatusSaved() { statusAction.value = null; loadData() }
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="List Cabang" subtitle="Lihat dan kelola data cabang organisasi" />

    <!-- Error message -->
    <div v-if="errorMsg" class="flex items-center gap-2 rounded-lg border border-red-200 dark:border-red-500/30
                                bg-red-50 dark:bg-red-900/20 px-4 py-3 text-sm text-red-700 dark:text-red-300">
      {{ errorMsg }}
    </div>

    <!-- Card: Toolbar + Pagination + Table (satu card bersambung) -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">

      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex items-center justify-between gap-3 flex-wrap" data-guide="branches.filters">
        <div class="flex items-center gap-3 flex-1 min-w-0">
          <div class="relative flex-1 max-w-xs">
            <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
            <Input size="sm" class="w-full pl-8"
              v-model="searchInput"
              placeholder="Cari kode/nama cabang..."
            />
          </div>
          <Select size="sm"
            v-model="statusFilter"
          >
            <option value="all">Semua</option>
            <option value="active">Aktif</option>
            <option value="inactive">Tidak Aktif</option>
          </Select>
        </div>
        <Button
          v-if="auth.menus.includes('appadmin.branch.create' as MenuKey)"
          data-guide="branches.add"
          size="sm"
          @click="openAdd"
        >
          <Plus class="w-3.5 h-3.5 mr-1" /> Tambah Cabang
        </Button>
      </div>

      <!-- Pagination (SELALU di atas tabel) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between flex-wrap gap-x-3 gap-y-2" data-guide="branches.pagination">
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
          @prev="() => { if (page > 1) { page--; loadData() } }"
          @next="() => { if (page < totalPages) { page++; loadData() } }"
          @update:page-size="(s) => { pageSize = s; page = 1; loadData() }"
        />
      </div>

      <!-- Tabel -->
      <div class="overflow-x-auto" data-guide="branches.table">
        <table v-stack-mobile class="data-table">
          <thead>
            <tr>
              <th>Kode Cabang</th>
              <th>Nama Cabang</th>
              <th>Tipe Cabang</th>
              <th>Cabang Induk</th>
              <th>Status</th>
              <th class="text-right w-32 col-actions">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="6" class="py-8 text-center text-muted-foreground">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="6" class="py-8 text-center text-muted-foreground italic">
                Tidak ada data yang ditemukan.
              </td>
            </tr>
            <tr
              v-for="(row, idx) in rows"
              :key="row.branch_code"
            >
              <td class="font-mono">{{ row.branch_code }}</td>
              <td>{{ row.branch_name }}</td>
              <td>{{ getBranchTypeLabel(row.branch_type) }}</td>
              <td>
                <template v-if="row.parent_branch_name">
                  {{ row.parent_branch_name }}
                </template>
                <template v-else>
                  <span class="text-muted-foreground italic">-</span>
                </template>
              </td>
              <td>
                <span
                  :class="[
                    'inline-block px-1.5 py-px text-2xs font-semibold rounded',
                    row.is_active
                      ? 'bg-emerald-100 dark:bg-emerald-500/20 text-emerald-700 dark:text-emerald-300'
                      : 'bg-surface-muted text-muted'
                  ]"
                >
                  {{ row.is_active ? 'Aktif' : 'Tidak Aktif' }}
                </span>
              </td>
              <td class="text-right">
                <div class="flex items-center justify-end gap-1" :data-guide="idx === 0 ? 'branches.row-actions' : undefined">
                  <button aria-label="Edit"
                    v-if="auth.menus.includes('appadmin.branch.edit' as MenuKey)"
                    class="p-1 rounded hover:bg-muted transition-colors"
                    title="Edit"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-3.5 h-3.5 text-muted-foreground" />
                  </button>
                  <button :aria-label="row.is_active ? 'Nonaktifkan' : 'Aktifkan'"
                    v-if="auth.menus.includes('appadmin.branch.edit' as MenuKey)"
                    :class="[
                      'p-1 rounded transition-colors',
                      row.is_active
                        ? 'hover:bg-red-100 dark:hover:bg-red-500/20'
                        : 'hover:bg-emerald-100 dark:hover:bg-emerald-500/20'
                    ]"
                    :title="row.is_active ? 'Nonaktifkan' : 'Aktifkan'"
                    @click="openStatusConfirm(row, row.is_active ? 'deactivate' : 'activate')"
                  >
                    <PowerOff aria-hidden="true" v-if="row.is_active" class="w-3.5 h-3.5 text-red-500" />
                    <Power aria-hidden="true" v-else class="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <BranchFormModal
      v-if="showForm"
      :mode="formMode"
      :detail="formDetail"
      @close="showForm = false"
      @saved="onFormSaved"
    />

    <BranchStatusModal
      v-if="statusAction && selectedRow"
      :action="statusAction"
      :target="selectedRow"
      @close="statusAction = null"
      @saved="onStatusSaved"
    />
  </div>
</template>
