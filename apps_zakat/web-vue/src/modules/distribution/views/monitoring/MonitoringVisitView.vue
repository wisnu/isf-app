<script setup lang="ts">
import type { MenuKey } from '@/shared/constants/menu-keys'
import { Eye, Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { defaultPeriod, dmy } from '@/shared/utils/date'
import { usePermission } from '@/shared/composables/usePermission'

import MonitoringVisitDeleteDialog from '../../components/monitoring/MonitoringVisitDeleteDialog.vue'
import MonitoringVisitFormDialog from '../../components/monitoring/MonitoringVisitFormDialog.vue'
import {
  API_PREFIX,
  type FormMode,
  type MonitoringVisitDetail,
  type MonitoringVisitRow,
} from '../../components/monitoring/types'

const PAGE_TITLE = 'Monitoring Program Penyaluran'

const toast = useToast()
const MENU_KEY: MenuKey = 'distribution.monitoring.list'
const { canAdd, canEdit, canDelete, canDetail } = usePermission(MENU_KEY)

const rows = ref<MonitoringVisitRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)

// Filters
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
const selected = ref<MonitoringVisitDetail | null>(null)

onMounted(loadData)
onBeforeUnmount(() => { requestId++ })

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
      page: String(page.value),
      page_size: String(pageSize.value),
      begin_date: beginDate.value,
      end_date: endDate.value,
    })
    const res = await api.get<{
      rows: MonitoringVisitRow[]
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

async function getDetail(visitId: number) {
  try {
    const res = await api.get<MonitoringVisitDetail>(`${API_PREFIX}/${visitId}`)
    return res
  } catch (e) {
    toast.add({
      severity: 'error',
      summary: 'Gagal',
      detail: 'Gagal memuat detail data',
      life: 3000,
    })
    return null
  }
}

function openAdd() {
  formMode.value = 'create'
  selected.value = null
  showForm.value = true
}

async function openWithDetail(row: MonitoringVisitRow, mode: FormMode) {
  const detail = await getDetail(row.visit_id)
  if (!detail) return
  formMode.value = mode
  selected.value = detail
  showForm.value = true
}

const openEdit = (row: MonitoringVisitRow) => openWithDetail(row, 'edit')
const openView = (row: MonitoringVisitRow) => openWithDetail(row, 'view')

async function openDelete(row: MonitoringVisitRow) {
  const detail = await getDetail(row.visit_id)
  if (!detail) return
  selected.value = detail
  showDelete.value = true
}
</script>

<template>
  <div class="space-y-4">
    <!-- Page Header -->
    <div class="flex items-center justify-between">
      <div>
        <h1 class="text-xl font-bold tracking-tight">{{ PAGE_TITLE }}</h1>
        <p class="text-sm text-muted-foreground mt-1">Pantau kegiatan kunjungan dan interaksi dengan penerima manfaat</p>
      </div>
    </div>

    <!-- Error Message -->
    <div v-if="errorMsg" class="flex items-center gap-2 rounded-lg border border-red-200 dark:border-red-500/30
                                 bg-red-50 dark:bg-red-900/20 px-4 py-3 text-sm text-red-700 dark:text-red-300">
      {{ errorMsg }}
    </div>

    <!-- Filter Card -->
    <div class="rounded-xl border border-border bg-surface overflow-hidden">
      <div class="p-4 border-b border-border" data-guide="monitoring.filters">
        <div class="flex flex-col gap-4 sm:flex-row sm:items-end">
          <div class="flex flex-col gap-1">
            <label class="text-sm font-medium text-foreground">Tanggal Awal</label>
            <DateField v-model="beginDate" />
          </div>
          <div class="flex flex-col gap-1">
            <label class="text-sm font-medium text-foreground">Tanggal Akhir</label>
            <DateField v-model="endDate" />
          </div>
          <Button :loading="loading" @click="tampilkan">Tampilkan Data</Button>
        </div>
      </div>

      <!-- Toolbar -->
      <div class="px-4 py-2.5 border-b border-border flex items-center justify-between gap-3">
        <div class="relative flex-1 max-w-xs">
          <Search class="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" />
          <Input
            :model-value="''"
            placeholder="Cari..."
            disabled
            class="h-8 pl-8 pr-3 text-xs"
          />
        </div>
        <Button
          v-if="canAdd"
          size="sm"
          data-guide="monitoring.add"
          @click="openAdd"
        >
          <Plus class="w-3.5 h-3.5 mr-1" /> Tambah
        </Button>
      </div>

      <!-- Pagination (above table) -->
      <div class="px-4 py-2 border-b border-border flex items-center justify-between flex-wrap gap-x-3 gap-y-2" data-guide="monitoring.pagination">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="totalRec > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, totalRec) }} dari {{ totalRec }} data
          </template>
          <template v-else>0 data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :loading="loading"
          :page-size="pageSize"
          @prev="page > 1 && (page--, loadData())"
          @next="page < totalPages && (page++, loadData())"
          @update:page-size="(s) => { pageSize = s; page = 1; loadData() }"
        />
      </div>

      <!-- Table -->
      <div class="overflow-x-auto" data-guide="monitoring.table">
        <table v-stack-mobile class="data-table">
          <thead>
            <tr>
              <th>Tanggal</th>
              <th>Mustahiq</th>
              <th>Program</th>
              <th>Detail Program</th>
              <th>Lokasi</th>
              <th class="text-right w-32 col-actions">Aksi</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="loading">
              <td colspan="6" class="py-8 text-center text-muted-foreground">Memuat...</td>
            </tr>
            <tr v-else-if="!rows.length">
              <td colspan="6" class="py-8 text-center text-muted-foreground italic">
                Tidak ada data pada periode ini — ubah filter tanggal
              </td>
            </tr>
            <tr
              v-for="row in rows"
              :key="row.visit_id"
            >
              <td>{{ dmy(row.visit_date) }}</td>
              <td>{{ row.mustahiq_name }}</td>
              <td>{{ row.program_name || '–' }}</td>
              <td>{{ row.mustahiq_product_name || '–' }}</td>
              <td>{{ row.visit_location }}</td>
              <td class="text-right">
                <div class="flex items-center justify-end gap-1">
                  <button v-if="canDetail" aria-label="Detail"
                    class="p-1 rounded hover:bg-muted transition-colors"
                    title="Detail"
                    @click="openView(row)"
                  >
                    <Eye aria-hidden="true" class="w-3.5 h-3.5 text-muted-foreground" />
                  </button>
                  <button aria-label="Ubah"
                    v-if="canEdit"
                    class="p-1 rounded hover:bg-muted transition-colors"
                    title="Ubah"
                    @click="openEdit(row)"
                  >
                    <Pencil aria-hidden="true" class="w-3.5 h-3.5 text-muted-foreground" />
                  </button>
                  <button v-if="canDelete" aria-label="Hapus"
                    class="p-1 rounded hover:bg-muted transition-colors"
                    title="Hapus"
                    @click="openDelete(row)"
                  >
                    <Trash2 aria-hidden="true" class="w-3.5 h-3.5 text-red-500" />
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>

  <MonitoringVisitFormDialog
    v-model:visible="showForm"
    :mode="formMode"
    :detail="selected"
    @saved="loadData"
  />

  <MonitoringVisitDeleteDialog
    v-model:visible="showDelete"
    :data="selected"
    @deleted="loadData"
  />
</template>
