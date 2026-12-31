<script setup lang="ts">
import type { MenuKey } from '@/shared/constants/menu-keys'
import { Eye, Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { usePermission } from '@/shared/composables/usePermission'
import { defaultPeriod, dmy } from '@/shared/utils/date'

import RealizationReturnDeleteModal from '../../components/realization-return/RealizationReturnDeleteModal.vue'
import RealizationReturnFormDialog from '../../components/realization-return/RealizationReturnFormDialog.vue'
import { API_PREFIX, formatAmount } from '../../components/realization-return/helpers'
import type {
  FormMode,
  RealizationReturnDetail,
  RealizationReturnRow,
} from '../../components/realization-return/types'

const toast = useToast()
const MENU_KEY: MenuKey = 'distribution.realization-return.list'
const { canAdd, canEdit, canDelete, canDetail } = usePermission(MENU_KEY)

const rows = ref<RealizationReturnRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)

const initialPeriod = defaultPeriod()
const beginDate = ref(initialPeriod.date_from)
const endDate = ref(initialPeriod.date_to)
let appliedBeginDate = beginDate.value
let appliedEndDate = endDate.value
let requestId = 0

// Modal state
const showForm = shallowRef(false)
const formMode = shallowRef<FormMode>('create')
const showDelete = shallowRef(false)
const selected = ref<RealizationReturnDetail | null>(null)

async function loadData() {
  const currentRequest = ++requestId
  errorMsg.value = null
  if (!beginDate.value || !endDate.value) {
    errorMsg.value = 'Tanggal awal dan tanggal akhir wajib diisi.'
  } else if (beginDate.value > endDate.value) {
    errorMsg.value = 'Tanggal awal tidak boleh melebihi tanggal akhir.'
  }
  if (errorMsg.value) {
    rows.value = []
    totalRec.value = 0
    totalPages.value = 1
    page.value = 1
    loading.value = false
    toast.warning(errorMsg.value)
    return
  }
  if (beginDate.value !== appliedBeginDate || endDate.value !== appliedEndDate) {
    page.value = 1
    appliedBeginDate = beginDate.value
    appliedEndDate = endDate.value
  }
  loading.value = true
  rows.value = []
  try {
    const params = new URLSearchParams({
      begin_date: beginDate.value,
      end_date: endDate.value,
      page: String(page.value),
      page_size: String(pageSize.value),
    })
    const res = await api.get<{
      rows: RealizationReturnRow[]
      pagination: { page: number; page_size: number; total: number; total_pages: number }
    }>(`${API_PREFIX}?${params}`)
    if (currentRequest !== requestId) return
    rows.value = res.rows
    totalRec.value = res.pagination.total
    totalPages.value = res.pagination.total_pages || 1
  } catch (e) {
    if (currentRequest !== requestId) return
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
    totalRec.value = 0
    totalPages.value = 1
    page.value = 1
    toast.error(errorMsg.value)
  } finally {
    if (currentRequest === requestId) loading.value = false
  }
}

async function tampilkan() {
  page.value = 1
  await loadData()
}

onMounted(loadData)
onBeforeUnmount(() => { requestId++ })

async function getDetail(returnId: number): Promise<RealizationReturnDetail | null> {
  try {
    const res = await api.get<RealizationReturnDetail>(`${API_PREFIX}/${returnId}`)
    return res
  } catch {
    toast.add({ severity: 'error', summary: 'Gagal', detail: 'Gagal memuat detail data', life: 3000 })
    return null
  }
}

function openCreate() {
  formMode.value = 'create'
  showForm.value = true
}

async function openWithDetail(row: RealizationReturnRow, mode: FormMode) {
  const detail = await getDetail(row.return_id)
  if (!detail) return
  selected.value = detail
  formMode.value = mode
  showForm.value = true
}

const openEdit = (row: RealizationReturnRow) => openWithDetail(row, 'edit')
const openView = (row: RealizationReturnRow) => openWithDetail(row, 'view')

async function openDelete(row: RealizationReturnRow) {
  const detail = await getDetail(row.return_id)
  if (!detail) return
  selected.value = detail
  showDelete.value = true
}

function onDeleted() {
  selected.value = null
  loadData()
}
</script>

<template>
  <div class="space-y-4">
    <PageHeader title="Pengembalian Realisasi Program" subtitle="Kelola pengembalian dana dari realisasi program penyaluran.">
      <template #actions>
        <Button v-if="canAdd" :icon="Plus" size="sm" data-guide="return.add" @click="openCreate">Tambah</Button>
      </template>
    </PageHeader>

    <!-- ── Toolbar ── -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="flex flex-wrap items-end gap-3 border-b border-border px-4 py-3" data-guide="return.filters">
        <div class="flex flex-wrap items-end gap-2 flex-1">
          <div class="flex flex-col gap-1">
            <span class="text-xs text-muted">Tanggal Dari</span>
            <DateField v-model="beginDate" class="w-36" />
          </div>
          <div class="flex flex-col gap-1">
            <span class="text-xs text-muted">s/d</span>
            <DateField v-model="endDate" class="w-36" />
          </div>
          <Button variant="outline" :icon="Search" @click="tampilkan" :loading="loading">
            Tampilkan
          </Button>
        </div>
      </div>

      <!-- ── Pagination ── -->
      <div class="border-b border-border px-4 py-2 flex items-center justify-between flex-wrap gap-x-3 gap-y-2" data-guide="return.pagination">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} data
          </template>
          <template v-else>0 data</template>
        </span>
        <TablePagination
          :page="page"
          :page-size="pageSize"
          :loading="loading"
          :total-pages="totalPages"
          @prev="page > 1 && (page--, loadData())"
          @next="page < totalPages && (page++, loadData())"
          @update:page-size="(s) => { pageSize = s; page = 1; loadData() }"
        />
      </div>

      <!-- ── Table ── -->
      <div class="overflow-x-auto" data-guide="return.table">
        <div v-if="errorMsg" class="p-4 text-sm text-red-600 dark:text-red-400">{{ errorMsg }}</div>
        <div v-else-if="loading" class="p-8 text-center text-sm text-subtle">Memuat...</div>
        <div v-else-if="rows.length === 0" class="p-8 text-center text-sm text-subtle">
          Tidak ada data pada periode ini — ubah filter tanggal
        </div>
        <DataTable v-else :value="rows" striped-rows class="text-sm">
          <Column class="w-[130px]" field="return_date" header="Tgl Pengembalian">
            <template #body="{ data }">{{ dmy(data.return_date) }}</template>
          </Column>
          <Column class="w-[160px]" field="memo_number" header="No Memo" />
          <Column field="return_description" header="Keterangan" />
          <Column class="w-[140px] text-right" field="realization_amount" header="Nilai Realisasi">
            <template #body="{ data }">
              <span class="font-mono">{{ formatAmount(data.realization_amount) }}</span>
            </template>
          </Column>
          <Column class="w-[150px] text-right" field="return_amount" header="Nilai Pengembalian">
            <template #body="{ data }">
              <span class="font-mono text-emerald-700 dark:text-emerald-400">{{ formatAmount(data.return_amount) }}</span>
            </template>
          </Column>
          <Column class="w-[130px] text-center" header="Aksi">
            <template #body="{ data }">
              <div class="flex justify-center gap-1">
                <button v-if="canDetail" aria-label="Detail"
                  class="rounded p-1 text-muted hover:bg-surface-muted hover:text-foreground"
                  title="Detail"
                  @click="openView(data)"
                >
                  <Eye aria-hidden="true" :size="15" />
                </button>
                <button v-if="canEdit" aria-label="Ubah"
                  class="rounded p-1 text-blue-500 hover:bg-blue-50 hover:text-blue-700 dark:hover:text-blue-300 dark:hover:bg-blue-900"
                  title="Ubah"
                  @click="openEdit(data)"
                >
                  <Pencil aria-hidden="true" :size="15" />
                </button>
                <button v-if="canDelete" aria-label="Hapus"
                  class="rounded p-1 text-red-500 hover:bg-red-50 hover:text-red-700 dark:hover:text-red-300 dark:hover:bg-red-900"
                  title="Hapus"
                  @click="openDelete(data)"
                >
                  <Trash2 aria-hidden="true" :size="15" />
                </button>
              </div>
            </template>
          </Column>
        </DataTable>
      </div>
    </div>


    <RealizationReturnFormDialog
      v-model:visible="showForm"
      :mode="formMode"
      :detail="selected"
      @saved="loadData"
    />

    <RealizationReturnDeleteModal
      v-model:open="showDelete"
      :data="selected"
      @deleted="onDeleted"
    />
  </div>
</template>
