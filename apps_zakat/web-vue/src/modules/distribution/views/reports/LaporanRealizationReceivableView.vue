<script setup lang="ts">
import { Download, FileText } from 'lucide-vue-next'
import { computed, ref, shallowRef } from 'vue'

import Alert from '@/shared/components/Alert.vue'
import Button from '@/shared/components/Button.vue'
import DateField from '@/shared/components/DateField.vue'
import TablePagination from '@/shared/components/TablePagination.vue'
import { api, ApiError } from '@/shared/api/client'
import { dmy, toIsoDate } from '@/shared/utils/date'

interface ReceivableRow {
  id: number
  realization_date: string
  memo_number: string
  realization_type: string
  description: string | null
  realization_amount: number
  lpj_amount: number
  remaining_receivable: number
  employee_name: string | null
  inputer_realization: string
  inputer_lpj: string | null
}

interface ListResponse {
  rows: ReceivableRow[]
  total: number
  page: number
  page_size: number
}

const loading = shallowRef(false)
const exporting = shallowRef(false)
const errorMsg = shallowRef<string | null>(null)

const today = new Date()
const dateFrom = shallowRef(toIsoDate(today))
const dateTo = shallowRef(toIsoDate(today))

const rows = ref<ReceivableRow[]>([])
const total = ref(0)
const page = shallowRef(1)
const pageSize = 25

const hasData = computed(() => rows.value.length > 0)
const totalPages = computed(() => Math.max(1, Math.ceil(total.value / pageSize)))

const idr = new Intl.NumberFormat('id-ID', { minimumFractionDigits: 0, maximumFractionDigits: 0 })
const fmt = (n: number) => idr.format(Math.round(n ?? 0))

const realizationTypeLabel = (type: string) => {
  const map: Record<string, string> = { 'R': 'Rutin', 'N': 'Non Rutin' }
  return map[type] || type
}

async function fetchData() {
  if (loading.value) return
  loading.value = true
  errorMsg.value = null
  page.value = 1
  try {
    const params = new URLSearchParams({
      date_from: dateFrom.value,
      date_to: dateTo.value,
      page: String(page.value),
      page_size: String(pageSize),
    })

    const res = await api.get<ListResponse>(`/api/distribution/report/realization-receivable?${params}`)
    rows.value = res.rows
    total.value = res.total
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? e.message : 'Gagal memuat data'
    rows.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

async function exportExcel() {
  if (exporting.value) return
  exporting.value = true
  errorMsg.value = null
  try {
    const params = new URLSearchParams({
      date_from: dateFrom.value,
      date_to: dateTo.value,
    })

    const now = new Date()
    const ts = `${now.getFullYear()}${String(now.getMonth() + 1).padStart(2, '0')}${String(now.getDate()).padStart(2, '0')}`
    await api.downloadBlob(
      `/api/distribution/report/realization-receivable/export.xlsx?${params}`,
      `laporan-piutang-realisasi-${ts}.xlsx`
    )
  } catch (e) {
    errorMsg.value = e instanceof ApiError ? `Export gagal: ${e.message}` : 'Export gagal'
  } finally {
    exporting.value = false
  }
}

function onPageChange(event: { page: number; rows: number }) {
  page.value = event.page + 1
  fetchData()
}
</script>

<template>
  <div class="space-y-4">
    <div>
      <h1 class="text-xl font-bold tracking-tight">Laporan Piutang Realisasi Penyaluran</h1>
      <p class="text-sm text-muted">Daftar piutang realisasi yang masih outstanding</p>
    </div>

    <!-- Filter Card -->
    <div class="rounded-xl border border-border bg-surface p-4 flex flex-wrap items-end gap-4" data-guide="dist-report.filters">
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Periode Dari</label>
        <DateField v-model="dateFrom" />
      </div>
      <div class="flex flex-col gap-1">
        <label class="text-xs font-medium text-muted">Periode S/D</label>
        <DateField v-model="dateTo" />
      </div>
      <Button size="sm" class="gap-1.5 h-9" data-guide="dist-report.show" :disabled="loading" @click="fetchData">
        <FileText class="w-4 h-4" :class="{ 'animate-pulse': loading }" />
        {{ loading ? 'Memuat...' : 'Tampilkan' }}
      </Button>
      <Button variant="outline" size="sm" class="gap-1.5 h-9" data-guide="dist-report.export" :disabled="exporting || loading || !hasData" @click="exportExcel">
        <Download class="w-4 h-4" :class="{ 'animate-pulse': exporting }" />
        {{ exporting ? 'Mengekspor…' : 'Export Excel' }}
      </Button>
    </div>

    <!-- Error Alert -->
    <Alert v-if="errorMsg" variant="destructive" class="text-sm">{{ errorMsg }}</Alert>

    <!-- Empty State -->
    <div v-if="!hasData && !loading" class="flex flex-col items-center justify-center py-16 text-subtle" data-guide="dist-report.empty">
      <FileText class="w-12 h-12 mb-3 opacity-40" />
      <p class="text-sm">Isi filter dan klik <strong>Tampilkan</strong> untuk melihat data</p>
    </div>

    <!-- Data Section -->
    <template v-else>
      <!-- Pagination Info and Controls (ABOVE table) -->
      <div v-if="hasData || loading" class="px-4 py-2 border-b border-border flex items-center justify-between flex-wrap gap-x-3 gap-y-2">
        <span class="text-xs text-muted tabular-nums">
          <template v-if="loading">Memuat...</template>
          <template v-else-if="total > 0">
            {{ (page - 1) * pageSize + 1 }}–{{ Math.min(page * pageSize, total) }} dari {{ total }} data
          </template>
          <template v-else>Tidak ada data</template>
        </span>
        <TablePagination
          :page="page"
          :total-pages="totalPages"
          :total="total"
          :page-size="pageSize"
          @prev="page > 1 && (page--, fetchData())"
          @next="page < totalPages && (page++, fetchData())"
        />
      </div>

      <!-- Table -->
      <div class="rounded-xl border border-border bg-surface overflow-hidden" data-guide="dist-report.table">
        <div class="overflow-x-auto">
          <table class="data-table data-table-compact">
            <thead>
              <tr>
                <th>No</th>
                <th>Tgl Realisasi</th>
                <th>No Memo</th>
                <th>Jenis</th>
                <th>Keterangan</th>
                <th class="text-right">Nominal Realisasi</th>
                <th class="text-right">Nominal LPJ</th>
                <th class="text-right">Sisa Piutang</th>
                <th>Nama Karyawan</th>
                <th>Inputer Realisasi</th>
                <th>Inputer LPJ</th>
              </tr>
            </thead>
            <tbody>
              <tr v-if="loading">
                <td colspan="11" class="py-8 text-center text-muted-foreground">Memuat...</td>
              </tr>
              <tr v-else-if="!rows.length">
                <td colspan="11" class="py-8 text-center text-muted-foreground italic">
                  Tidak ada data yang ditemukan.
                </td>
              </tr>
              <tr v-for="(row, idx) in rows" :key="row.id">
                <td>{{ (page - 1) * pageSize + idx + 1 }}</td>
                <td class="whitespace-nowrap">{{ dmy(row.realization_date) }}</td>
                <td>{{ row.memo_number }}</td>
                <td>{{ realizationTypeLabel(row.realization_type) }}</td>
                <td class="cell-text">{{ row.description || '-' }}</td>
                <td class="text-right tabular-nums whitespace-nowrap">{{ fmt(row.realization_amount) }}</td>
                <td class="text-right tabular-nums whitespace-nowrap">{{ fmt(row.lpj_amount) }}</td>
                <td class="text-right tabular-nums whitespace-nowrap">{{ fmt(row.remaining_receivable) }}</td>
                <td>{{ row.employee_name || '-' }}</td>
                <td>{{ row.inputer_realization }}</td>
                <td>{{ row.inputer_lpj || '-' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </template>
  </div>
</template>
