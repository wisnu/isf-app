<script setup lang="ts">
import { Eye, Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { ref, shallowRef, watch } from 'vue'
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import PageHeader from '@/shared/components/PageHeader.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy, todayIso } from '@/shared/utils/date'

import RealizationReturnDeleteModal from '../../components/realization-return/RealizationReturnDeleteModal.vue'
import RealizationReturnFormDialog from '../../components/realization-return/RealizationReturnFormDialog.vue'
import { API_PREFIX, formatAmount } from '../../components/realization-return/helpers'
import type {
  FormMode,
  RealizationReturnDetail,
  RealizationReturnRow,
} from '../../components/realization-return/types'

const toast = useToast()

const rows = ref<RealizationReturnRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const hasLoaded = shallowRef(false)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)

const beginDate = ref(todayIso())
const endDate = ref(todayIso())

// Modal state
const showForm = shallowRef(false)
const formMode = shallowRef<FormMode>('create')
const showDelete = shallowRef(false)
const selected = ref<RealizationReturnDetail | null>(null)

async function loadData() {
  if (!hasLoaded.value) return
  loading.value = true
  errorMsg.value = null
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
    rows.value = res.rows
    totalRec.value = res.pagination.total
    totalPages.value = res.pagination.total_pages
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
  } finally {
    loading.value = false
  }
}

async function tampilkan() {
  page.value = 1
  hasLoaded.value = true
  await loadData()
}

watch(page, loadData)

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
        <Button :icon="Plus" size="sm" @click="openCreate">Tambah</Button>
      </template>
    </PageHeader>

    <!-- ── Toolbar ── -->
    <div class="flex flex-wrap items-end gap-3 rounded-t border bg-surface px-4 py-3">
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
    <div class="border-x border-border bg-surface px-4 py-2">
      <TablePagination
        :page="page"
        :page-size="pageSize"
        :total="totalRec"
        :total-pages="totalPages"
        @update:page="page = $event"
      />
    </div>

    <!-- ── Table ── -->
    <div class="rounded-b border bg-surface dark:border-border overflow-x-auto">
      <div v-if="errorMsg" class="p-4 text-sm text-red-600 dark:text-red-400">{{ errorMsg }}</div>
      <div v-else-if="!hasLoaded" class="p-8 text-center text-sm text-subtle">
        Pilih periode lalu klik Tampilkan
      </div>
      <div v-else-if="loading" class="p-8 text-center text-sm text-subtle">Memuat...</div>
      <div v-else-if="rows.length === 0" class="p-8 text-center text-sm text-subtle">
        Tidak ada data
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
              <button aria-label="Tampilkan"
                class="rounded p-1 text-muted hover:bg-surface-muted hover:text-foreground"
                title="Tampilkan"
                @click="openView(data)"
              >
                <Eye aria-hidden="true" :size="15" />
              </button>
              <button aria-label="Ubah"
                class="rounded p-1 text-blue-500 hover:bg-blue-50 hover:text-blue-700 dark:hover:text-blue-300 dark:hover:bg-blue-900"
                title="Ubah"
                @click="openEdit(data)"
              >
                <Pencil aria-hidden="true" :size="15" />
              </button>
              <button aria-label="Hapus"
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
