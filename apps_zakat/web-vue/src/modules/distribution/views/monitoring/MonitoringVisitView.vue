<script setup lang="ts">
import { Eye, Pencil, Plus, Search, Trash2 } from 'lucide-vue-next'
import { onMounted, ref, shallowRef } from 'vue'

import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import Input from '@/shared/components/Input.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { useToast } from '@/shared/composables/useToast'
import { dmy, toIsoDate } from '@/shared/utils/date'
import { useAuthStore } from '@/app/stores/auth.store'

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
const auth = useAuthStore()

const rows = ref<MonitoringVisitRow[]>([])
const loading = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)
const hasLoaded = shallowRef(false)
const page = shallowRef(1)
const pageSize = shallowRef(25)
const totalPages = shallowRef(1)
const totalRec = shallowRef(0)

// Filters
const beginDate = ref('')
const endDate = ref('')

// Modal state
const showForm = shallowRef(false)
const formMode = shallowRef<FormMode>('create')
const showDelete = shallowRef(false)
const selected = ref<MonitoringVisitDetail | null>(null)

onMounted(() => {
  beginDate.value = toIsoDate(new Date())
  endDate.value = toIsoDate(new Date())
})

async function loadData() {
  if (!hasLoaded.value) return
  loading.value = true
  errorMsg.value = null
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
        <h1 class="text-2xl font-bold tracking-tight">{{ PAGE_TITLE }}</h1>
        <p class="text-sm text-muted-foreground mt-1">Pantau kegiatan kunjungan dan interaksi dengan penerima manfaat</p>
      </div>
    </div>

    <!-- Error Message -->
    <div v-if="errorMsg" class="flex items-center gap-2 rounded-lg border border-red-200 dark:border-red-500/30
                                 bg-red-50 dark:bg-red-900/20 px-4 py-3 text-sm text-red-700 dark:text-red-300">
      {{ errorMsg }}
    </div>

    <!-- Filter Card -->
    <div class="rounded-xl border border-border bg-surface p-4">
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

    <!-- Empty State (before data is loaded) -->
    <div v-if="!hasLoaded" class="flex flex-col items-center justify-center h-48 rounded-xl border border-dashed border-border bg-muted/50">
      <p class="text-muted-foreground text-sm">Pilih periode lalu klik "Tampilkan Data" untuk melihat monitoring kunjungan</p>
    </div>

    <!-- Table Card (after data is loaded) -->
    <template v-else>
      <div class="rounded-xl border border-border bg-surface overflow-hidden">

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
            v-if="auth.user?.roles?.includes('DIST')"
            size="sm"
            @click="openAdd"
          >
            <Plus class="w-3.5 h-3.5 mr-1" /> Tambah
          </Button>
        </div>

        <!-- Pagination (above table) -->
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

        <!-- Table -->
        <div class="overflow-x-auto">
          <table class="w-full text-sm">
            <thead class="text-2xs text-muted uppercase tracking-widest border-b border-border">
              <tr>
                <th class="px-4 py-2 text-left font-medium">Tanggal</th>
                <th class="px-4 py-2 text-left font-medium">Mustahiq</th>
                <th class="px-4 py-2 text-left font-medium">Program</th>
                <th class="px-4 py-2 text-left font-medium">Detail Program</th>
                <th class="px-4 py-2 text-left font-medium">Lokasi</th>
                <th class="px-4 py-2 text-right font-medium w-32">Aksi</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-border">
              <tr v-if="loading">
                <td colspan="6" class="px-4 py-8 text-center text-muted-foreground text-xs">Memuat...</td>
              </tr>
              <tr v-else-if="!rows.length">
                <td colspan="6" class="px-4 py-8 text-center text-muted-foreground text-xs italic">
                  Tidak ada data yang ditemukan.
                </td>
              </tr>
              <tr
                v-for="row in rows"
                :key="row.visit_id"
                class="hover:bg-muted/30 transition-colors"
              >
                <td class="px-4 py-1 text-xs">{{ dmy(row.visit_date) }}</td>
                <td class="px-4 py-1 text-xs">{{ row.mustahiq_name }}</td>
                <td class="px-4 py-1 text-xs">{{ row.program_name || '–' }}</td>
                <td class="px-4 py-1 text-xs">{{ row.mustahiq_product_name || '–' }}</td>
                <td class="px-4 py-1 text-xs">{{ row.visit_location }}</td>
                <td class="px-4 py-1 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <button aria-label="Lihat"
                      class="p-1 rounded hover:bg-muted transition-colors"
                      title="Lihat"
                      @click="openView(row)"
                    >
                      <Eye aria-hidden="true" class="w-3.5 h-3.5 text-muted-foreground" />
                    </button>
                    <button aria-label="Ubah"
                      v-if="auth.user?.roles?.includes('DIST')"
                      class="p-1 rounded hover:bg-muted transition-colors"
                      title="Ubah"
                      @click="openEdit(row)"
                    >
                      <Pencil aria-hidden="true" class="w-3.5 h-3.5 text-muted-foreground" />
                    </button>
                    <button aria-label="Hapus"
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
    </template>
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
